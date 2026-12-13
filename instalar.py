"""Instalación de A3I en un solo paso (RF-023), en Arch, Mac y Windows.

Lo lanzan instalar.sh (Arch y Mac) e instalar.bat (Windows) con Python 3.14. En orden:
MariaDB, .venv con requirements.txt, .env, certificados, TLS en MariaDB, reset de la BD,
conexión como la app, pruebas y un resumen. Pregunta antes de instalar nada.

    python3.14 instalar.py [--en-seco] [--nuevo] [--mostrar-claves]

--en-seco: enseña lo que haría sin cambiar nada (solo consulta el estado del equipo).
--nuevo: contraseñas y certificados nuevos aunque ya los haya.
--mostrar-claves: el resumen enseña las contraseñas de los usuarios de BD de la app.
"""

import argparse
import getpass
import glob
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "db"))
import reset  # noqa: E402  (db/reset.py, solo librería estándar)

ENV = RAIZ / ".env"
ENV_EJEMPLO = RAIZ / ".env.example"
CERTIFICADOS = RAIZ / "db" / "certificados"
ARCHIVOS_CERTIFICADO = ("ca.pem", "servidor.pem", "servidor-key.pem")
NOMBRE_TLS = "a3i-tls.cnf"
VERSION_TLS = "TLSv1.2,TLSv1.3"

# Se lanza con el Python del .venv (el que tiene PyMySQL): conecta como a3i_login con
# la misma función, el mismo TLS y el mismo ca.pem del .env que la app
CODIGO_CONEXION = ("from app.model import repositorio\n"
                   "repositorio._conectar(*repositorio._credenciales_login()).close()\n")
MENSAJE_TLS = (
    "La app no puede conectar con la BD (a3i_login con TLS): es un problema de TLS. Revisa "
    "que MariaDB haya cargado {tls} (SHOW VARIABLES LIKE 'have_ssl' tiene que dar YES), que "
    "DB_SSL_CA del .env apunte al ca.pem de db/certificados y que MariaDB use los "
    "certificados copiados de esa misma carpeta (si no, lanza el instalador con --nuevo)."
)

# Motivo de las pruebas que se saltan por el sistema operativo
SOLO_ARCH_Y_MAC = "Solo en Arch y Mac"
# Una saltada solo avisa si su motivo habla de la BD; las demás (sistema operativo,
# openssl...) no aplican en este sistema
PALABRAS_BD = ("MariaDB", "reset")

# brew services vuelve antes de que MariaDB abra el socket
SEGUNDOS_ESPERA_MARIADB = 30

AVISO_CLAVES = ("Aviso: se enseñan solo para depurar en un equipo de pruebas; "
                "en una instalación real las contraseñas no se muestran.")


class ErrorInstalacion(Exception):
    pass


def configuracion_tls(carpeta: str) -> str:
    """Sección de MariaDB con los certificados de esa carpeta (rutas con /)."""
    return (f"[mariadb]\nssl_ca = {carpeta}/ca.pem\nssl_cert = {carpeta}/servidor.pem\n"
            f"ssl_key = {carpeta}/servidor-key.pem\ntls_version = {VERSION_TLS}\n")


def contrasena_nueva() -> str:
    # 48 caracteres hexadecimales: cumple el formato que pide reset.py
    return secrets.token_hex(24)


def texto_env(actual: str | None, plantilla: str, nuevo: bool) -> tuple[str, list[str]]:
    """El .env que hay que escribir y las claves que se generan.

    Conserva las contraseñas que ya hay salvo con nuevo; rellena las que faltan o están
    vacías. Si una que hay no tiene el formato bueno, ErrorInstalacion."""
    lineas = (actual if actual is not None and not nuevo else plantilla).splitlines()
    presentes = reset.leer_env_texto("\n".join(lineas))
    generadas = []
    resultado = []
    for linea in lineas:
        clave = linea.partition("=")[0].strip()
        if clave in reset.CLAVES:
            valor = presentes.get(clave, "")
            if nuevo or not valor:
                valor = contrasena_nueva()
                generadas.append(clave)
            elif not reset.PATRON_CLAVE.fullmatch(valor):
                raise ErrorInstalacion(f"{clave} del .env no tiene el formato bueno: "
                                       "arréglala o lanza el instalador con --nuevo.")
            linea = f"{clave}={valor}"
        resultado.append(linea)
    for clave in reset.CLAVES:
        if clave not in presentes and clave not in generadas:
            resultado.append(f"{clave}={contrasena_nueva()}")
            generadas.append(clave)
    if "DB_SSL_CA" not in presentes:
        resultado.append("DB_SSL_CA=db/certificados/ca.pem")
    return "\n".join(resultado) + "\n", generadas


def resultado_pruebas(codigo: int, salida: str) -> str:
    """Lo que dice el resumen de las pruebas, a partir de la salida de unittest -v.

    Solo avisan las saltadas cuyo motivo tiene alguna de PALABRAS_BD."""
    if codigo != 0:
        return "con fallos (mira arriba)"
    # unittest -v escribe «... skipped 'motivo'» por cada una
    motivos = re.findall(r"\.\.\. skipped (.*)$", salida, re.MULTILINE)
    avisos = sum(any(palabra in motivo for palabra in PALABRAS_BD) for motivo in motivos)
    del_sistema = len(motivos) - avisos
    if avisos:
        texto = "1 prueba saltada" if avisos == 1 else f"{avisos} pruebas saltadas"
        return (f"{texto}: es señal de que no conectan con la BD "
                "(revisa MariaDB, el .env y los certificados)")
    if del_sistema:
        return f"todas bien ({del_sistema} no aplican en este sistema)"
    return "todas bien"


class Instalador:
    def __init__(self, en_seco: bool = False, nuevo: bool = False,
                 mostrar_claves: bool = False) -> None:
        self.en_seco = en_seco
        self.nuevo = nuevo
        self.mostrar_claves = mostrar_claves
        self.paso = 0
        self.resultado_pruebas = "sin lanzar"

    # Utilidades

    def titulo(self, texto: str) -> None:
        self.paso += 1
        print(f"\n{self.paso}. {texto}")

    def consultar(self, orden: list[str], **opciones) -> subprocess.CompletedProcess:
        """Solo lee el estado del equipo: se lanza también en seco."""
        return subprocess.run(orden, capture_output=True, text=True, **opciones)

    def ejecutar(self, orden: list[str], entrada: bytes | None = None,
                 descripcion: str = "") -> None:
        """Cambia algo: en seco solo se enseña."""
        texto = shlex.join(orden) + (f"   ({descripcion})" if descripcion else "")
        print(f"   $ {texto}")
        if self.en_seco:
            return
        if subprocess.run(orden, input=entrada).returncode != 0:
            raise ErrorInstalacion(f"Ha fallado: {shlex.join(orden)}")

    def preguntar(self, pregunta: str) -> bool:
        if self.en_seco:
            print(f"   ? {pregunta} [s/N] (en seco: sí)")
            return True
        return input(f"   ? {pregunta} [s/N] ").strip().lower() in ("s", "si", "sí")

    def escribir(self, ruta: Path, texto: str, modo: int = 0o644) -> None:
        print(f"   escribe {ruta}")
        if self.en_seco:
            return
        ruta.write_text(texto, encoding="utf-8")
        os.chmod(ruta, modo)

    # Pasos

    def instalar(self, sistema: "Sistema") -> None:
        print(f"Instalación de A3I en {sistema.nombre}" + (" (en seco)" if self.en_seco else ""))
        self.titulo("MariaDB")
        sistema.preparar_mariadb(self)
        self.titulo("Entorno de Python (.venv y requirements.txt)")
        self.preparar_venv(sistema)
        self.titulo("Contraseñas (.env)")
        self.preparar_env()
        self.titulo("Certificados (db/certificados)")
        self.preparar_certificados(sistema)
        self.titulo("TLS en MariaDB")
        sistema.configurar_tls(self)
        self.titulo("Base de datos (reset)")
        self.resetear(sistema)
        self.titulo("Conexión como la app (a3i_login con TLS)")
        self.comprobar_conexion(sistema)
        self.titulo("Pruebas")
        self.probar(sistema)
        self.resumen(sistema)

    def preparar_venv(self, sistema: "Sistema") -> None:
        python = sistema.python_venv()
        if not python.exists():
            self.ejecutar([sys.executable, "-m", "venv", str(RAIZ / ".venv")])
        else:
            print(f"   ya existe {python.parent.parent}")
        self.ejecutar([str(python), "-m", "pip", "install", "-q", "-r",
                       str(RAIZ / "requirements.txt")])

    def preparar_env(self) -> None:
        actual = ENV.read_text(encoding="utf-8") if ENV.exists() else None
        texto, generadas = texto_env(actual, ENV_EJEMPLO.read_text(encoding="utf-8"),
                                     self.nuevo)
        if actual is not None and not generadas and texto == actual:
            print(f"   se conservan las contraseñas de {ENV}")
            return
        if generadas:
            print(f"   contraseñas nuevas: {', '.join(generadas)}")
        # Solo lo puede leer su dueño: lleva las contraseñas
        self.escribir(ENV, texto, 0o600)

    def preparar_certificados(self, sistema: "Sistema") -> None:
        if (CERTIFICADOS / "ca.pem").exists() and not self.nuevo:
            print(f"   se conservan los de {CERTIFICADOS}")
            return
        if CERTIFICADOS.exists():
            print(f"   borra {CERTIFICADOS}")
            if not self.en_seco:
                shutil.rmtree(CERTIFICADOS)
        self.ejecutar([str(sistema.python_venv()), str(RAIZ / "db" / "certificados.py")])

    def resetear(self, sistema: "Sistema") -> None:
        with sistema.cliente_root(self) as orden:
            print(f"   $ {shlex.join(orden)}   (SQL del reset por la entrada estándar)")
            if self.en_seco:
                return
            try:
                codigo = reset.resetear(orden)
            except reset.ErrorReset as error:
                raise ErrorInstalacion(str(error)) from error
            if codigo != 0:
                raise ErrorInstalacion("El reset de la BD ha fallado (mira el mensaje de arriba)")

    def comprobar_conexion(self, sistema: "Sistema") -> None:
        orden = [str(sistema.python_venv()), "-c", CODIGO_CONEXION]
        print(f"   $ {orden[0]} -c (conecta con app/model/repositorio.py)")
        if self.en_seco:
            return
        resultado = subprocess.run(orden, cwd=RAIZ, capture_output=True, text=True)
        if resultado.returncode != 0:
            lineas = resultado.stderr.strip().splitlines()
            if lineas:
                print(f"   error: {lineas[-1]}")
            raise ErrorInstalacion(MENSAJE_TLS.format(tls=NOMBRE_TLS))
        print("   conecta bien")

    def probar(self, sistema: "Sistema") -> None:
        orden = [str(sistema.python_venv()), "-m", "unittest", "-v"]
        print(f"   $ {shlex.join(orden)}")
        if self.en_seco:
            return
        # unittest escribe en stderr: con -v sale el motivo de cada saltada. Se enseña
        # solo desde los fallos o el «Ran N tests», sin la línea de cada prueba
        resultado = subprocess.run(orden, cwd=RAIZ, stderr=subprocess.PIPE, text=True)
        inicio = re.search(r"^(=+|-+)$", resultado.stderr, re.MULTILINE)
        sys.stderr.write(resultado.stderr[inicio.start():] if inicio else resultado.stderr)
        self.resultado_pruebas = resultado_pruebas(resultado.returncode, resultado.stderr)

    def resumen(self, sistema: "Sistema") -> None:
        print("\nResumen")
        print(f"   Pruebas: {self.resultado_pruebas}")
        print(f"   Contraseñas de la app: {ENV}")
        print(f"   Entrar a la BD para depurar: {sistema.entrar_bd()}")
        print(f"   Arrancar la app: {sistema.arrancar()}")
        if self.mostrar_claves:
            print(f"\n   {AVISO_CLAVES}")
            if self.en_seco and not ENV.exists():
                print("   (en seco no hay .env todavía)")
                return
            valores = reset.leer_env(ENV)
            for clave in reset.CLAVES:
                print(f"   {clave}={valores.get(clave, '')}")


class Sistema:
    nombre = ""

    def python_venv(self) -> Path:
        return RAIZ / ".venv" / "bin" / "python"

    def preparar_mariadb(self, instalador: Instalador) -> None:
        raise NotImplementedError

    def configurar_tls(self, instalador: Instalador) -> None:
        raise NotImplementedError

    def cliente_root(self, instalador: Instalador):
        """Context manager con la orden del cliente de MariaDB como root."""
        raise NotImplementedError

    def entrar_bd(self) -> str:
        return "sudo mariadb a3i"

    def arrancar(self) -> str:
        return "./iniciar.sh"


class _OrdenFija:
    def __init__(self, orden: list[str]) -> None:
        self.orden = orden

    def __enter__(self) -> list[str]:
        return self.orden

    def __exit__(self, *_) -> bool:
        return False


class Arch(Sistema):
    nombre = "Arch"
    CARPETA = "/etc/my.cnf.d"

    def preparar_mariadb(self, instalador: Instalador) -> None:
        if instalador.consultar(["pacman", "-Q", "mariadb"]).returncode != 0:
            if not instalador.preguntar("Falta MariaDB. ¿La instalo con pacman (sudo)?"):
                raise ErrorInstalacion("Sin MariaDB no se puede seguir")
            instalador.ejecutar(["sudo", "pacman", "-S", "--needed", "--noconfirm", "mariadb"])
        else:
            print("   MariaDB ya está instalada")
        if instalador.consultar(["systemctl", "is-active", "--quiet", "mariadb"]).returncode == 0:
            print("   el servicio mariadb está en marcha")
            return
        # La primera vez hay que crear la carpeta de datos antes de arrancar
        if instalador.consultar(["sudo", "test", "-d", "/var/lib/mysql/mysql"]).returncode:
            instalador.ejecutar(["sudo", "mariadb-install-db", "--user=mysql", "--basedir=/usr",
                                 "--datadir=/var/lib/mysql"], descripcion="primera vez")
        instalador.ejecutar(["sudo", "systemctl", "enable", "--now", "mariadb"])

    def configurar_tls(self, instalador: Instalador) -> None:
        # MariaDB va como el usuario mysql y no lee la carpeta personal: se copian
        destino = f"{self.CARPETA}/certificados"
        instalador.ejecutar(["sudo", "install", "-d", "-o", "mysql", "-g", "mysql", "-m", "750",
                             destino])
        instalador.ejecutar(["sudo", "install", "-o", "mysql", "-g", "mysql", "-m", "644",
                             str(CERTIFICADOS / "ca.pem"), str(CERTIFICADOS / "servidor.pem"),
                             destino])
        instalador.ejecutar(["sudo", "install", "-o", "mysql", "-g", "mysql", "-m", "600",
                             str(CERTIFICADOS / "servidor-key.pem"), destino])
        instalador.ejecutar(["sudo", "tee", f"{self.CARPETA}/{NOMBRE_TLS}"],
                            entrada=configuracion_tls(destino).encode(),
                            descripcion="configuración por la entrada estándar")
        instalador.ejecutar(["sudo", "systemctl", "restart", "mariadb"])

    def cliente_root(self, instalador: Instalador) -> _OrdenFija:
        return _OrdenFija(["sudo", "mariadb"])


class Mac(Sistema):
    nombre = "Mac"

    def __init__(self) -> None:
        brew = shutil.which("brew")
        if brew is None:
            raise ErrorInstalacion("Falta Homebrew: instálalo desde https://brew.sh y vuelve "
                                   "a lanzar ./instalar.sh")
        self.prefijo = subprocess.run([brew, "--prefix"], capture_output=True,
                                      text=True).stdout.strip()

    def preparar_mariadb(self, instalador: Instalador) -> None:
        if instalador.consultar(["brew", "list", "--versions", "mariadb"]).returncode != 0:
            if not instalador.preguntar("Falta MariaDB. ¿La instalo con brew?"):
                raise ErrorInstalacion("Sin MariaDB no se puede seguir")
            instalador.ejecutar(["brew", "install", "mariadb"])
        else:
            print("   MariaDB ya está instalada")
        instalador.ejecutar(["brew", "services", "start", "mariadb"])
        self.esperar_mariadb(instalador)

    def configurar_tls(self, instalador: Instalador) -> None:
        etc = Path(self.prefijo) / "etc"
        carpeta = etc / "my.cnf.d"
        self.incluir_carpeta(instalador, etc / "my.cnf", carpeta)
        # macOS no deja al servicio leer Descargas, Documentos ni Escritorio: se copian
        destino = carpeta / "certificados"
        print(f"   copia los certificados a {destino}")
        if not instalador.en_seco:
            destino.mkdir(parents=True, exist_ok=True)
            os.chmod(destino, 0o700)
            for nombre in ARCHIVOS_CERTIFICADO:
                shutil.copy2(CERTIFICADOS / nombre, destino / nombre)
                os.chmod(destino / nombre, 0o600 if nombre.endswith("-key.pem") else 0o644)
        instalador.escribir(carpeta / NOMBRE_TLS, configuracion_tls(destino.as_posix()))
        instalador.ejecutar(["brew", "services", "restart", "mariadb"])
        self.esperar_mariadb(instalador)

    def esperar_mariadb(self, instalador: Instalador) -> None:
        """Prueba mariadb-admin ping cada segundo hasta que responda."""
        print(f"   espera a que MariaDB responda (mariadb-admin ping, hasta "
              f"{SEGUNDOS_ESPERA_MARIADB} s)")
        if instalador.en_seco:
            return
        for segundo in range(SEGUNDOS_ESPERA_MARIADB):
            if instalador.consultar(["mariadb-admin", "ping"]).returncode == 0:
                print(f"   MariaDB responde ({segundo} s)")
                return
            time.sleep(1)
        raise ErrorInstalacion(
            f"MariaDB no responde después de {SEGUNDOS_ESPERA_MARIADB} s. Mira si está en "
            f"marcha con «brew services list» y su registro de errores en "
            f"{self.prefijo}/var/mysql/*.err, y vuelve a lanzar ./instalar.sh")

    def incluir_carpeta(self, instalador: Instalador, my_cnf: Path, carpeta: Path) -> None:
        """Añade «!includedir <carpeta>» al my.cnf si no lo tiene, con copia en my.cnf.bak."""
        incluir = f"!includedir {carpeta.as_posix()}"
        texto = my_cnf.read_text(encoding="utf-8") if my_cnf.exists() else ""
        if re.search(r"^\s*!includedir\s+\S*my\.cnf\.d/?\s*$", texto, re.MULTILINE):
            print(f"   {my_cnf} ya incluye {carpeta}")
            return
        if not instalador.preguntar(f"{my_cnf} no incluye {carpeta}. ¿Le añado «{incluir}» "
                                    f"(con copia en {my_cnf.name}.bak)?"):
            raise ErrorInstalacion(f"Sin «{incluir}» en {my_cnf}, MariaDB no carga el TLS")
        print(f"   copia {my_cnf} a {my_cnf.name}.bak y le añade «{incluir}»")
        if instalador.en_seco:
            return
        if my_cnf.exists():
            shutil.copy2(my_cnf, my_cnf.with_name(my_cnf.name + ".bak"))
        with my_cnf.open("a", encoding="utf-8") as archivo:
            archivo.write(f"\n{incluir}\n")

    def cliente_root(self, instalador: Instalador) -> _OrdenFija:
        # Homebrew deja entrar sin sudo al usuario que la instaló
        return _OrdenFija(["mariadb"])

    def entrar_bd(self) -> str:
        return "mariadb a3i"


class _ClienteWindows:
    """Archivo temporal de opciones con la contraseña de root, que se borra al salir."""

    def __init__(self, mariadb: str, contrasena: str) -> None:
        self.mariadb = mariadb
        self.contrasena = contrasena
        self.archivo: str | None = None

    def __enter__(self) -> list[str]:
        descriptor, self.archivo = tempfile.mkstemp(suffix=".cnf")
        with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
            archivo.write(f"[client]\npassword={self.contrasena}\n")
        orden = [self.mariadb, f"--defaults-extra-file={self.archivo}", "-u", "root"]
        if (CERTIFICADOS / "ca.pem").exists():
            orden.append(f"--ssl-ca={CERTIFICADOS / 'ca.pem'}")
        return orden

    def __exit__(self, *_) -> bool:
        if self.archivo is not None:
            os.remove(self.archivo)
        return False


class Windows(Sistema):
    nombre = "Windows"
    SERVICIO = "MariaDB"

    def __init__(self) -> None:
        self._contrasena: str | None = None

    def python_venv(self) -> Path:
        return RAIZ / ".venv" / "Scripts" / "python.exe"

    def mariadb(self) -> str | None:
        encontrados = sorted(glob.glob(r"C:\Program Files\MariaDB *\bin\mariadb.exe"))
        return encontrados[-1] if encontrados else None

    def my_ini(self, instalador: Instalador) -> Path | None:
        """El my.ini con el que arranca el servicio (--defaults-file)."""
        salida = instalador.consultar(["sc", "qc", self.SERVICIO]).stdout
        encontrado = re.search(r'--defaults-file="?([^"\r\n]+?my\.ini)', salida)
        return Path(encontrado.group(1)) if encontrado else None

    def preparar_mariadb(self, instalador: Instalador) -> None:
        if self.mariadb() is None:
            if not instalador.preguntar("Falta MariaDB. ¿La instalo con winget? "
                                        "El asistente te pedirá la contraseña de root"):
                raise ErrorInstalacion("Sin MariaDB no se puede seguir")
            instalador.ejecutar(["winget", "install", "-e", "--id", "MariaDB.Server",
                                 "--interactive"])
        else:
            print(f"   MariaDB ya está instalada ({self.mariadb()})")
        # net start falla si ya está en marcha, y tras instalarla con winget ya lo está
        if self.en_marcha(instalador):
            print(f"   el servicio {self.SERVICIO} está en marcha")
            return
        instalador.ejecutar(["net", "start", self.SERVICIO])

    def en_marcha(self, instalador: Instalador) -> bool:
        salida = instalador.consultar(["sc", "query", self.SERVICIO]).stdout
        # «STATE» sale traducido según el idioma de Windows; «4  RUNNING» no
        return re.search(r":\s*4\s+RUNNING", salida) is not None

    def configurar_tls(self, instalador: Instalador) -> None:
        my_ini = self.my_ini(instalador)
        if my_ini is None:
            if instalador.en_seco:
                print("   (en seco: no hay servicio MariaDB todavía)")
                return
            raise ErrorInstalacion("No encuentro el my.ini del servicio MariaDB")
        # El servicio puede no leer la carpeta del usuario: se copian junto a los datos
        datos = my_ini.parent
        destino = datos / "certificados"
        print(f"   copia los certificados a {destino}")
        if not instalador.en_seco:
            destino.mkdir(exist_ok=True)
            for nombre in ARCHIVOS_CERTIFICADO:
                shutil.copy2(CERTIFICADOS / nombre, destino / nombre)
        instalador.escribir(datos / NOMBRE_TLS, configuracion_tls(destino.as_posix()))
        incluir = f"!include {(datos / NOMBRE_TLS).as_posix()}"
        texto = my_ini.read_text(encoding="utf-8") if my_ini.exists() else ""
        if incluir in texto:
            print(f"   {my_ini} ya incluye {NOMBRE_TLS}")
        else:
            print(f"   copia {my_ini} a {my_ini.name}.bak y le añade «{incluir}»")
            if not instalador.en_seco:
                shutil.copy2(my_ini, my_ini.with_name(my_ini.name + ".bak"))
                with my_ini.open("a", encoding="utf-8") as archivo:
                    archivo.write(f"\n{incluir}\n")
        instalador.ejecutar(["net", "stop", self.SERVICIO])
        instalador.ejecutar(["net", "start", self.SERVICIO])

    def cliente_root(self, instalador: Instalador) -> _ClienteWindows:
        mariadb = self.mariadb() or r"C:\Program Files\MariaDB …\bin\mariadb.exe"
        if self._contrasena is None and not instalador.en_seco:
            # Se pide cada vez y no se guarda en ningún sitio
            self._contrasena = getpass.getpass("   Contraseña de root de MariaDB: ")
        return _ClienteWindows(mariadb, self._contrasena or "")

    def entrar_bd(self) -> str:
        return f'"{self.mariadb() or "mariadb.exe"}" -u root -p a3i'

    def arrancar(self) -> str:
        return "iniciar.bat"


def sistema_actual() -> Sistema:
    if sys.platform == "win32":
        return Windows()
    if sys.platform == "darwin":
        return Mac()
    if sys.platform.startswith("linux") and Path("/etc/arch-release").exists():
        return Arch()
    raise ErrorInstalacion("Este instalador es para Arch, Mac y Windows")


def main(argumentos: list[str] | None = None) -> int:
    lector = argparse.ArgumentParser(description="Instala A3I en un solo paso.")
    lector.add_argument("--en-seco", action="store_true",
                        help="enseña lo que haría sin cambiar nada")
    lector.add_argument("--nuevo", action="store_true",
                        help="contraseñas y certificados nuevos aunque ya los haya")
    lector.add_argument("--mostrar-claves", action="store_true",
                        help="enseña las contraseñas de la app en el resumen")
    opciones = lector.parse_args(argumentos)
    instalador = Instalador(opciones.en_seco, opciones.nuevo, opciones.mostrar_claves)
    try:
        instalador.instalar(sistema_actual())
    except ErrorInstalacion as error:
        print(f"\nNo se ha podido terminar: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInstalación cancelada.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
