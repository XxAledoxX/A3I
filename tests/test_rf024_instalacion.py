"""RF-024: instalación y arranque en un solo paso.

No tocan MariaDB ni la configuración del equipo: las órdenes se simulan y los archivos
van a carpetas temporales. Las de detectar el simulador lanzan procesos de verdad
(un Python que espera) y se saltan en Windows.

    python -m unittest -v tests.test_rf024_instalacion
"""

import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import iniciar
import instalar
from db import certificados

# El mismo módulo que usa instalar.py (lo importa desde db/)
reset = instalar.reset

RAIZ = Path(__file__).resolve().parent.parent
PLANTILLA = (RAIZ / ".env.example").read_text(encoding="utf-8")


def _carpeta(prueba: unittest.TestCase, nombre: str = "a3i") -> Path:
    carpeta = Path(tempfile.mkdtemp(prefix=nombre))
    prueba.addCleanup(shutil.rmtree, carpeta, True)
    return carpeta


def _env_valido() -> str:
    return instalar.texto_env(None, PLANTILLA, False)[0]


class PruebasEnv(unittest.TestCase):

    def test_sin_env_genera_las_cinco(self):
        texto, generadas = instalar.texto_env(None, PLANTILLA, False)
        valores = reset.leer_env_texto(texto)
        self.assertEqual(generadas, list(reset.CLAVES))
        for clave in reset.CLAVES:
            self.assertRegex(valores[clave], reset.PATRON_CLAVE)
        self.assertEqual(len({valores[clave] for clave in reset.CLAVES}), 5)
        self.assertEqual(valores["DB_SSL_CA"], "db/certificados/ca.pem")
        self.assertEqual(valores["DB_HOST"], "127.0.0.1")

    def test_con_env_se_conservan(self):
        actual = _env_valido()
        self.assertEqual(instalar.texto_env(actual, PLANTILLA, False), (actual, []))

    def test_solo_rellena_la_que_falta(self):
        actual = _env_valido()
        tech = reset.leer_env_texto(actual)["DB_PASSWORD_TECH"]
        texto, generadas = instalar.texto_env(
            actual.replace(f"DB_PASSWORD_TECH={tech}", "DB_PASSWORD_TECH="), PLANTILLA, False)
        self.assertEqual(generadas, ["DB_PASSWORD_TECH"])
        antes, despues = reset.leer_env_texto(actual), reset.leer_env_texto(texto)
        self.assertNotEqual(despues["DB_PASSWORD_TECH"], "")
        self.assertEqual(despues["DB_PASSWORD_LOGIN"], antes["DB_PASSWORD_LOGIN"])

    def test_formato_malo_se_para(self):
        actual = _env_valido()
        tech = reset.leer_env_texto(actual)["DB_PASSWORD_TECH"]
        with self.assertRaises(instalar.ErrorInstalacion):
            instalar.texto_env(actual.replace(tech, "corta"), PLANTILLA, False)

    def test_nuevo_las_cambia_todas(self):
        actual = _env_valido()
        texto, generadas = instalar.texto_env(actual, PLANTILLA, True)
        self.assertEqual(generadas, list(reset.CLAVES))
        antes, despues = reset.leer_env_texto(actual), reset.leer_env_texto(texto)
        for clave in reset.CLAVES:
            self.assertNotEqual(antes[clave], despues[clave])


class PruebasReset(unittest.TestCase):

    def _proyecto(self, env: str | None) -> Path:
        raiz = _carpeta(self)
        (raiz / "db").mkdir()
        (raiz / "db" / "002_b.sql").write_text("SELECT 2;\n", encoding="utf-8")
        (raiz / "db" / "001_a.sql").write_text("SELECT 1;\n", encoding="utf-8")
        (raiz / "db" / "nota.sql").write_text("NO\n", encoding="utf-8")
        if env is not None:
            (raiz / ".env").write_text(env, encoding="utf-8")
        return raiz

    def test_sql_en_orden_con_las_claves_delante(self):
        raiz = self._proyecto(_env_valido())
        with mock.patch.object(reset.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 0)) as run:
            self.assertEqual(reset.resetear(["mariadb", "-u", "root", "-p"], raiz), 0)
        orden, sql = run.call_args.args[0], run.call_args.kwargs["input"].decode()
        claves = reset.leer_env(raiz / ".env")
        self.assertEqual(orden, ["mariadb", "-u", "root", "-p"])
        for clave, variable in reset.CLAVES.items():
            self.assertIn(f"SET @{variable} = '{claves[clave]}';", sql)
            # Por la entrada estándar, nunca en la línea de órdenes
            self.assertNotIn(claves[clave], " ".join(orden))
        self.assertTrue(sql.endswith("DROP DATABASE IF EXISTS a3i_lecturas;\n"
                                     "SELECT 1;\nSELECT 2;\n"))
        self.assertNotIn("NO", sql)

    def test_sin_env(self):
        with self.assertRaises(reset.ErrorReset) as error:
            reset.resetear(["mariadb"], self._proyecto(None))
        self.assertEqual(str(error.exception), reset.MENSAJE_SIN_ENV)

    def test_clave_que_no_vale(self):
        with self.assertRaises(reset.ErrorReset) as error:
            reset.claves_validas({clave: "corta" for clave in reset.CLAVES})
        self.assertIn("DB_PASSWORD_LOGIN", str(error.exception))

    def test_los_scripts_de_verdad_van_en_orden(self):
        nombres = [archivo.name for archivo in reset.scripts()]
        self.assertEqual(nombres, sorted(nombres))
        self.assertEqual(nombres[0], "001_esquema.sql")


class PruebasCertificados(unittest.TestCase):

    def setUp(self):
        self.carpeta = _carpeta(self) / "certificados"
        certificados.generar(self.carpeta)

    def test_cadena_y_extensiones(self):
        from cryptography import x509
        certificados.comprobar(self.carpeta)
        servidor = x509.load_pem_x509_certificate(
            (self.carpeta / "servidor.pem").read_bytes())
        nombres = servidor.extensions.get_extension_for_class(x509.SubjectAlternativeName)
        self.assertEqual(nombres.value.get_values_for_type(x509.DNSName), ["localhost"])
        self.assertEqual([str(ip) for ip in nombres.value.get_values_for_type(x509.IPAddress)],
                         ["127.0.0.1"])
        self.assertFalse(servidor.extensions.get_extension_for_class(
            x509.BasicConstraints).value.ca)

    @unittest.skipIf(sys.platform == "win32", "Windows no usa los permisos de Unix")
    def test_permisos(self):
        modos = {archivo.name: archivo.stat().st_mode & 0o777
                 for archivo in self.carpeta.iterdir()}
        self.assertEqual(modos, {"ca.pem": 0o644, "servidor.pem": 0o644,
                                 "ca-key.pem": 0o600, "servidor-key.pem": 0o600})
        self.assertEqual(self.carpeta.stat().st_mode & 0o777, 0o700)

    def test_no_pisa_los_que_hay(self):
        with self.assertRaises(certificados.ErrorCertificados):
            certificados.generar(self.carpeta)


class _Instalacion(unittest.TestCase):
    """Proyecto temporal: .env y certificados en una carpeta propia."""

    def setUp(self):
        raiz = _carpeta(self)
        self.env = raiz / ".env"
        self.certificados = raiz / "certificados"
        for nombre, valor in (("ENV", self.env), ("CERTIFICADOS", self.certificados)):
            mock.patch.object(instalar, nombre, valor).start()
        self.addCleanup(mock.patch.stopall)

    def _salida(self, funcion, *argumentos) -> str:
        texto = io.StringIO()
        with redirect_stdout(texto):
            funcion(*argumentos)
        return texto.getvalue()


class PruebasInstalador(_Instalacion):

    def test_orden_de_los_pasos(self):
        instalador = instalar.Instalador()
        pasos = []
        sistema = mock.Mock()
        sistema.preparar_mariadb.side_effect = lambda _: pasos.append("mariadb")
        sistema.configurar_tls.side_effect = lambda _: pasos.append("tls")
        for metodo in ("preparar_venv", "preparar_env", "preparar_certificados", "resetear",
                       "probar", "resumen"):
            mock.patch.object(instalador, metodo,
                              side_effect=lambda *_, m=metodo: pasos.append(m)).start()
        self._salida(instalador.instalar, sistema)
        self.assertEqual(pasos, ["mariadb", "preparar_venv", "preparar_env",
                                 "preparar_certificados", "tls", "resetear", "probar",
                                 "resumen"])

    def test_en_seco_no_cambia_nada(self):
        instalador = instalar.Instalador(en_seco=True, nuevo=True)
        consultas = mock.patch.object(instalador, "consultar",
                                      return_value=subprocess.CompletedProcess([], 0)).start()
        with mock.patch.object(instalar.subprocess, "run") as run, \
                mock.patch.object(instalar.reset, "resetear") as resetear:
            salida = self._salida(instalador.instalar, instalar.Arch())
        run.assert_not_called()
        resetear.assert_not_called()
        self.assertTrue(consultas.called)
        self.assertFalse(self.env.exists())
        self.assertFalse(self.certificados.exists())
        self.assertIn("$ sudo systemctl restart mariadb", salida)
        self.assertIn("$ sudo mariadb   (SQL del reset", salida)

    def test_conserva_el_env(self):
        self.env.write_text(_env_valido(), encoding="utf-8")
        antes = self.env.read_text(encoding="utf-8")
        salida = self._salida(instalar.Instalador().preparar_env)
        self.assertIn("se conservan", salida)
        self.assertEqual(self.env.read_text(encoding="utf-8"), antes)

    @unittest.skipIf(sys.platform == "win32", "Windows no usa los permisos de Unix")
    def test_env_nuevo_solo_para_su_dueno(self):
        self._salida(instalar.Instalador().preparar_env)
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)

    def test_mostrar_claves(self):
        self.env.write_text(_env_valido(), encoding="utf-8")
        claves = reset.leer_env(self.env)
        sistema = instalar.Arch()
        sin = self._salida(instalar.Instalador().resumen, sistema)
        con = self._salida(instalar.Instalador(mostrar_claves=True).resumen, sistema)
        self.assertIn("sudo mariadb a3i", sin)
        self.assertIn("./iniciar.sh", sin)
        self.assertIn(str(self.env), sin)
        self.assertNotIn(claves["DB_PASSWORD_LOGIN"], sin)
        self.assertIn(instalar.AVISO_CLAVES, con)
        for clave in reset.CLAVES:
            self.assertIn(f"{clave}={claves[clave]}", con)

    def test_configuracion_tls(self):
        texto = instalar.configuracion_tls("/etc/my.cnf.d/certificados")
        self.assertEqual(texto.splitlines(), [
            "[mariadb]",
            "ssl_ca = /etc/my.cnf.d/certificados/ca.pem",
            "ssl_cert = /etc/my.cnf.d/certificados/servidor.pem",
            "ssl_key = /etc/my.cnf.d/certificados/servidor-key.pem",
            "tls_version = TLSv1.2,TLSv1.3",
        ])


def _sc(estado: str) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], 0, f"        ESTADO             : {estado} \r\n", "")


class PruebasWindows(_Instalacion):

    def setUp(self):
        super().setUp()
        self.windows = instalar.Windows()
        mock.patch.object(self.windows, "mariadb", return_value="C:/MariaDB/bin/mariadb.exe").start()

    def _preparar(self, estado: str) -> list:
        instalador = instalar.Instalador()
        with mock.patch.object(instalador, "consultar", return_value=_sc(estado)), \
                mock.patch.object(instalador, "ejecutar") as ejecutar:
            self._salida(self.windows.preparar_mariadb, instalador)
        return [llamada.args[0] for llamada in ejecutar.call_args_list]

    def test_en_marcha_en_cualquier_idioma(self):
        instalador = instalar.Instalador()
        casos = [("STATE              : 4  RUNNING", True), (_sc("4  RUNNING").stdout, True),
                 (_sc("1  STOPPED").stdout, False), ("", False)]
        for salida, esperado in casos:
            with self.subTest(salida=salida), mock.patch.object(
                    instalador, "consultar",
                    return_value=subprocess.CompletedProcess([], 0, salida, "")):
                self.assertEqual(self.windows.en_marcha(instalador), esperado)

    def test_ya_en_marcha_no_lanza_net_start(self):
        self.assertEqual(self._preparar("4  RUNNING"), [])

    def test_parado_lanza_net_start(self):
        self.assertEqual(self._preparar("1  STOPPED"), [["net", "start", "MariaDB"]])

    def test_tls_con_include_y_copia_de_seguridad(self):
        datos = _carpeta(self, "MariaDB 12 data")
        my_ini = datos / "my.ini"
        my_ini.write_text("[mysqld]\ndatadir=C:/MariaDB/data\n", encoding="utf-8")
        original = my_ini.read_text(encoding="utf-8")
        certificados.generar(self.certificados)
        instalador = instalar.Instalador()
        mock.patch.object(self.windows, "my_ini", return_value=my_ini).start()
        mock.patch.object(instalador, "ejecutar").start()
        for _ in range(2):
            self._salida(self.windows.configurar_tls, instalador)
        incluir = f"!include {(datos / instalar.NOMBRE_TLS).as_posix()}"
        self.assertEqual(my_ini.read_text(encoding="utf-8").count(incluir), 1)
        self.assertEqual((datos / "my.ini.bak").read_text(encoding="utf-8"), original)
        for nombre in instalar.ARCHIVOS_CERTIFICADO:
            self.assertTrue((datos / "certificados" / nombre).is_file())
        self.assertIn(f"ssl_cert = {(datos / 'certificados').as_posix()}/servidor.pem",
                      (datos / instalar.NOMBRE_TLS).read_text(encoding="utf-8"))

    def test_contrasena_de_root_no_queda_en_ningun_sitio(self):
        cliente = instalar._ClienteWindows("mariadb.exe", "Root.Secreta1")
        with cliente as orden:
            archivo = Path(cliente.archivo)
            self.assertIn("password=Root.Secreta1", archivo.read_text(encoding="utf-8"))
            self.assertNotIn("Root.Secreta1", " ".join(orden))
        self.assertFalse(archivo.exists())

    def test_contrasena_de_root_se_pide_una_vez(self):
        instalador = instalar.Instalador()
        with mock.patch.object(instalar.getpass, "getpass", return_value="Root.Secreta1") as pedir:
            self.windows.cliente_root(instalador)
            self.windows.cliente_root(instalador)
        pedir.assert_called_once()


@unittest.skipIf(sys.platform == "win32", "Se prueba con pgrep y ps")
class PruebasDeteccionSimulador(unittest.TestCase):
    """Procesos de verdad: un Python que espera, con el nombre del simulador.

    pgrep solo devuelve los que lanza la prueba, por si hay un simulador de verdad en marcha."""

    def setUp(self):
        self.pids: set[str] = set()
        run = subprocess.run

        def solo_los_nuestros(orden, *argumentos, **opciones):
            resultado = run(orden, *argumentos, **opciones)
            if orden[0] == "pgrep":
                resultado.stdout = "\n".join(p for p in resultado.stdout.split() if p in self.pids)
            return resultado

        parche = mock.patch.object(iniciar.subprocess, "run", solo_los_nuestros)
        parche.start()
        self.addCleanup(parche.stop)

    def _proceso(self, orden: list[str]) -> None:
        proceso = subprocess.Popen(orden, stderr=subprocess.DEVNULL)
        self.pids.add(str(proceso.pid))
        self.addCleanup(proceso.wait)
        self.addCleanup(proceso.kill)
        time.sleep(0.3)

    def _lanzar(self, carpeta: Path, python: str = sys.executable) -> None:
        guion = carpeta / "simulador.py"
        guion.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
        self._proceso([python, str(guion)])

    def test_sin_simulador(self):
        self.assertFalse(iniciar.simulador_en_marcha())

    def test_ruta_con_espacios(self):
        self._lanzar(_carpeta(self, "carpeta con espacios "))
        self.assertTrue(iniciar.simulador_en_marcha())

    def test_python_en_ruta_con_espacios(self):
        carpeta = _carpeta(self, "otra carpeta ")
        python = carpeta / "python"
        python.symlink_to(sys.executable)
        self._lanzar(carpeta, str(python))
        self.assertTrue(iniciar.simulador_en_marcha())

    def test_otro_programa_que_lo_nombra_no_cuenta(self):
        self._proceso(["sleep", "60", "simulador.py"])
        self.assertFalse(iniciar.simulador_en_marcha())

    def test_es_simulador(self):
        casos = [
            (("python", "/a b/.venv/bin/python /a b/simulador.py"), True),
            (("/Users/x/My Apps/Python", '"/x y/simulador.py" --una-vez'), True),
            (("python.exe", r'"C:\Program Files\A3I\simulador.py"'), True),
            (("vim", "vim simulador.py"), False),
            (("python", "python simulador.py.bak"), False),
        ]
        for (programa, linea), esperado in casos:
            with self.subTest(linea=linea):
                self.assertEqual(iniciar.es_simulador(programa, linea), esperado)


class PruebasIniciar(unittest.TestCase):
    """La app y el simulador se simulan: no se abre ninguna ventana."""

    def setUp(self):
        mock.patch.object(iniciar, "comprobar_instalacion").start()
        mock.patch.object(iniciar, "comprobar_mariadb").start()
        self.app = mock.patch.object(iniciar.subprocess, "run",
                                     return_value=subprocess.CompletedProcess([], 0)).start()
        self.lanzar = mock.patch.object(iniciar, "lanzar_simulador").start()
        self.parar = mock.patch.object(iniciar, "parar").start()
        self.en_marcha = mock.patch.object(iniciar, "simulador_en_marcha",
                                           return_value=False).start()
        self.addCleanup(mock.patch.stopall)

    def _iniciar(self, *argumentos: str) -> int:
        with redirect_stdout(io.StringIO()):
            return iniciar.main(list(argumentos))

    def test_lanza_el_simulador_y_lo_para_al_cerrar(self):
        self.lanzar.return_value.wait.side_effect = subprocess.TimeoutExpired("x", 1)
        self.assertEqual(self._iniciar(), 0)
        self.lanzar.assert_called_once()
        self.assertTrue(str(self.app.call_args.args[0][-1]).endswith("main.py"))
        self.parar.assert_called_once_with(self.lanzar.return_value)

    def test_lo_para_aunque_la_app_falle(self):
        self.lanzar.return_value.wait.side_effect = subprocess.TimeoutExpired("x", 1)
        self.app.side_effect = RuntimeError("la app se ha caído")
        with self.assertRaises(RuntimeError):
            self._iniciar()
        self.parar.assert_called_once()

    def test_si_ya_hay_uno_no_lanza_otro(self):
        self.en_marcha.return_value = True
        self._iniciar()
        self.lanzar.assert_not_called()
        self.parar.assert_not_called()
        self.app.assert_called_once()

    def test_sin_simulador(self):
        self._iniciar("--sin-simulador")
        self.lanzar.assert_not_called()
        self.en_marcha.assert_not_called()
        self.app.assert_called_once()

    def test_simulador_que_se_para_al_arrancar(self):
        self.lanzar.return_value.wait.return_value = 1
        self.assertEqual(self._iniciar(), 0)
        self.parar.assert_not_called()
        self.app.assert_called_once()

    def test_sin_mariadb(self):
        iniciar.comprobar_mariadb.side_effect = iniciar.ErrorInicio("MariaDB no responde")
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()) as error:
            self.assertEqual(iniciar.main([]), 1)
        self.assertIn("MariaDB no responde", error.getvalue())
        self.app.assert_not_called()

    def test_mariadb_en_marcha(self):
        with mock.patch.object(iniciar.socket, "create_connection",
                               side_effect=ConnectionRefusedError):
            self.assertFalse(iniciar.mariadb_en_marcha("127.0.0.1", 3306))


class PruebasParar(unittest.TestCase):

    def test_para_un_proceso_de_verdad(self):
        proceso = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(lambda: proceso.poll() is None and proceso.kill())
        iniciar.parar(proceso)
        self.assertIsNotNone(proceso.poll())


if __name__ == "__main__":
    unittest.main()
