"""RF-023: instalación y arranque en un solo paso.

No tocan MariaDB ni la configuración del equipo: las órdenes se simulan y los archivos
van a carpetas temporales. Las de detectar el simulador lanzan procesos de verdad
(un Python que espera) y se saltan en Windows.

    python -m unittest -v tests.test_rf023_instalacion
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

    @unittest.skipIf(sys.platform == "win32", instalar.SOLO_ARCH_Y_MAC)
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
        mock.patch.object(instalador, "comprobar_conexion",
                          side_effect=lambda *_: pasos.append("comprobar_conexion")).start()
        self._salida(instalador.instalar, sistema)
        self.assertEqual(pasos, ["mariadb", "preparar_venv", "preparar_env",
                                 "preparar_certificados", "tls", "resetear",
                                 "comprobar_conexion", "probar", "resumen"])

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

    @unittest.skipIf(sys.platform == "win32", instalar.SOLO_ARCH_Y_MAC)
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


class PruebasMac(_Instalacion):
    """Homebrew simulado: el prefijo es una carpeta temporal con su etc/my.cnf."""

    def setUp(self):
        super().setUp()
        self.prefijo = _carpeta(self, "homebrew")
        (self.prefijo / "etc").mkdir()
        self.my_cnf = self.prefijo / "etc" / "my.cnf"
        self.carpeta = self.prefijo / "etc" / "my.cnf.d"
        brew_prefix = subprocess.CompletedProcess([], 0, f"{self.prefijo}\n", "")
        with mock.patch.object(instalar.shutil, "which", return_value="/opt/homebrew/bin/brew"), \
                mock.patch.object(instalar.subprocess, "run", return_value=brew_prefix):
            self.mac = instalar.Mac()
        certificados.generar(self.certificados)
        self.instalador = instalar.Instalador()
        mock.patch.object(self.instalador, "ejecutar").start()
        self.preguntar = mock.patch.object(self.instalador, "preguntar", return_value=True).start()
        self.ping = mock.patch.object(self.instalador, "consultar",
                                      return_value=subprocess.CompletedProcess([], 0)).start()
        self.dormir = mock.patch.object(instalar.time, "sleep").start()

    def _configurar(self, veces: int = 1) -> None:
        for _ in range(veces):
            self._salida(self.mac.configurar_tls, self.instalador)

    def test_anade_includedir_una_vez_con_copia(self):
        self.my_cnf.write_text("[client-server]\n", encoding="utf-8")
        self._configurar(2)
        incluir = f"!includedir {self.carpeta.as_posix()}"
        self.assertEqual(self.my_cnf.read_text(encoding="utf-8").count(incluir), 1)
        self.assertEqual((self.prefijo / "etc" / "my.cnf.bak").read_text(encoding="utf-8"),
                         "[client-server]\n")
        self.preguntar.assert_called_once()

    def test_ya_incluida_no_pregunta_ni_copia(self):
        texto = f"[client-server]\n!includedir {self.carpeta.as_posix()}/\n"
        self.my_cnf.write_text(texto, encoding="utf-8")
        self._configurar()
        self.preguntar.assert_not_called()
        self.assertEqual(self.my_cnf.read_text(encoding="utf-8"), texto)
        self.assertFalse((self.prefijo / "etc" / "my.cnf.bak").exists())

    def test_si_dice_que_no_se_para_sin_tocar_nada(self):
        self.my_cnf.write_text("[client-server]\n", encoding="utf-8")
        self.preguntar.return_value = False
        with self.assertRaises(instalar.ErrorInstalacion):
            self._configurar()
        self.assertEqual(self.my_cnf.read_text(encoding="utf-8"), "[client-server]\n")
        self.assertFalse(self.carpeta.exists())

    def test_certificados_copiados_fuera_de_la_carpeta_personal(self):
        self.my_cnf.write_text("[client-server]\n", encoding="utf-8")
        self._configurar()
        destino = self.carpeta / "certificados"
        for nombre in instalar.ARCHIVOS_CERTIFICADO:
            self.assertEqual((destino / nombre).read_bytes(),
                             (self.certificados / nombre).read_bytes())
        tls = (self.carpeta / instalar.NOMBRE_TLS).read_text(encoding="utf-8")
        self.assertIn(f"ssl_key = {destino.as_posix()}/servidor-key.pem", tls)
        self.assertNotIn(self.certificados.as_posix(), tls)

    @unittest.skipIf(sys.platform == "win32", instalar.SOLO_ARCH_Y_MAC)
    def test_la_clave_solo_para_su_dueno(self):
        self.my_cnf.write_text("[client-server]\n", encoding="utf-8")
        self._configurar()
        destino = self.carpeta / "certificados"
        self.assertEqual((destino / "servidor-key.pem").stat().st_mode & 0o777, 0o600)
        self.assertEqual((destino / "ca.pem").stat().st_mode & 0o777, 0o644)

    def test_en_seco_no_cambia_nada(self):
        self.my_cnf.write_text("[client-server]\n", encoding="utf-8")
        self._salida(self.mac.configurar_tls, instalar.Instalador(en_seco=True))
        self.assertEqual(self.my_cnf.read_text(encoding="utf-8"), "[client-server]\n")
        self.assertFalse(self.carpeta.exists())

    def test_espera_a_mariadb_tras_reiniciar(self):
        self.my_cnf.write_text("[client-server]\n", encoding="utf-8")
        orden = mock.Mock()
        orden.attach_mock(self.instalador.ejecutar, "ejecutar")
        orden.attach_mock(self.ping, "consultar")
        self._configurar()
        self.assertEqual([c[0] for c in orden.mock_calls][-2:], ["ejecutar", "consultar"])
        self.assertEqual(orden.mock_calls[-2].args[0], ["brew", "services", "restart", "mariadb"])
        self.assertEqual(orden.mock_calls[-1].args[0], ["mariadb-admin", "ping"])

    def test_espera_hasta_que_responde(self):
        mal, bien = subprocess.CompletedProcess([], 1), subprocess.CompletedProcess([], 0)
        self.ping.side_effect = [mal, mal, bien]
        salida = self._salida(self.mac.esperar_mariadb, self.instalador)
        self.assertEqual(self.ping.call_count, 3)
        self.assertEqual(self.dormir.call_count, 2)
        self.assertIn("MariaDB responde (2 s)", salida)

    def test_si_no_responde_se_para_con_mensaje(self):
        self.ping.return_value = subprocess.CompletedProcess([], 1)
        with self.assertRaises(instalar.ErrorInstalacion) as error:
            self._salida(self.mac.esperar_mariadb, self.instalador)
        self.assertEqual(self.ping.call_count, instalar.SEGUNDOS_ESPERA_MARIADB)
        self.assertIn("MariaDB no responde después de 30 s", str(error.exception))
        self.assertIn("brew services list", str(error.exception))

    def test_tambien_espera_al_arrancar(self):
        self._salida(self.mac.preparar_mariadb, self.instalador)
        self.assertEqual(self.ping.call_args_list[-1].args[0], ["mariadb-admin", "ping"])

    def test_root_sin_sudo(self):
        with self.mac.cliente_root(self.instalador) as orden:
            self.assertEqual(orden, ["mariadb"])
        resumen = self._salida(instalar.Instalador().resumen, self.mac)
        self.assertIn("Entrar a la BD para depurar: mariadb a3i", resumen)
        self.assertNotIn("sudo", resumen)


class PruebasConexionApp(_Instalacion):
    """La conexión como la app se simula: no se conecta a MariaDB."""

    def _comprobar(self, resultado: subprocess.CompletedProcess,
                   en_seco: bool = False) -> tuple[str, mock.Mock]:
        with mock.patch.object(instalar.subprocess, "run", return_value=resultado) as run:
            salida = self._salida(instalar.Instalador(en_seco=en_seco).comprobar_conexion,
                                  instalar.Arch())
        return salida, run

    def test_conecta_como_la_app(self):
        salida, run = self._comprobar(subprocess.CompletedProcess([], 0, "", ""))
        orden = run.call_args.args[0]
        self.assertEqual(orden[:2], [str(instalar.Arch().python_venv()), "-c"])
        self.assertIn("repositorio._conectar(*repositorio._credenciales_login())", orden[2])
        self.assertEqual(run.call_args.kwargs["cwd"], instalar.RAIZ)
        self.assertIn("conecta bien", salida)

    def test_si_falla_para_y_dice_que_es_tls(self):
        error = "pymysql.err.OperationalError: (2026, 'SSL connection error')"
        with self.assertRaises(instalar.ErrorInstalacion) as fallo:
            self._comprobar(subprocess.CompletedProcess([], 1, "", f"Traceback\n{error}\n"))
        self.assertIn("problema de TLS", str(fallo.exception))
        self.assertIn("DB_SSL_CA", str(fallo.exception))
        self.assertIn(instalar.NOMBRE_TLS, str(fallo.exception))

    def test_ensena_el_error(self):
        error = "pymysql.err.OperationalError: (2026, 'SSL connection error')"
        fallo = subprocess.CompletedProcess([], 1, "", f"Traceback\n{error}\n")
        texto = io.StringIO()
        with redirect_stdout(texto), self.assertRaises(instalar.ErrorInstalacion), \
                mock.patch.object(instalar.subprocess, "run", return_value=fallo):
            instalar.Instalador().comprobar_conexion(instalar.Arch())
        self.assertIn(f"error: {error}", texto.getvalue())

    def test_en_seco_no_conecta(self):
        _, run = self._comprobar(subprocess.CompletedProcess([], 1, "", ""), en_seco=True)
        run.assert_not_called()


def _saltadas(numero: int, motivo: str = "MariaDB no disponible") -> str:
    """Salida de unittest -v con numero pruebas saltadas por ese motivo."""
    lineas = "".join(f"test_{i} ... skipped {motivo!r}\n" for i in range(numero))
    return f"{lineas}\nRan {numero} tests\n\nOK (skipped={numero})\n"


class PruebasResumenPruebas(_Instalacion):

    def test_resultado(self):
        casos = [
            (0, "Ran 10 tests\n\nOK\n", "todas bien"),
            (0, "OK (expected failures=1)\n", "todas bien"),
            (1, "FAILED (failures=2, skipped=3)\n", "con fallos (mira arriba)"),
        ]
        for codigo, salida, esperado in casos:
            with self.subTest(salida=salida):
                self.assertEqual(instalar.resultado_pruebas(codigo, salida), esperado)

    def test_saltadas_no_es_todas_bien(self):
        for salida, numero in ((_saltadas(250), "250 pruebas saltadas"),
                               (_saltadas(1), "1 prueba saltada")):
            with self.subTest(salida=salida):
                texto = instalar.resultado_pruebas(0, salida)
                self.assertTrue(texto.startswith(numero))
                self.assertIn("no conectan con la BD", texto)
                self.assertNotIn("todas bien", texto)

    def test_las_del_sistema_no_avisan(self):
        salida = (f"test_a ... ok\ntest_b ... skipped {instalar.SOLO_ARCH_Y_MAC!r}\n"
                  "test_c ... skipped 'Falta openssl'\n\nOK (skipped=2)\n")
        self.assertEqual(instalar.resultado_pruebas(0, salida),
                         "todas bien (2 no aplican en este sistema)")

    def test_mezcla_solo_avisa_de_las_otras(self):
        salida = (f"test_a ... skipped {instalar.SOLO_ARCH_Y_MAC!r}\n"
                  "test_b ... skipped 'MariaDB no disponible'\n"
                  "test_c ... skipped 'Falta openssl'\n"
                  "test_d ... skipped 'tech1 está bloqueado: ejecuta ./db/reset_db.sh'\n"
                  "test_e ... skipped 'Falta a3i_simulador (RF-029) o MariaDB'\n"
                  "test_f ... ok\n\nRan 6 tests\n\nOK (skipped=5)\n")
        texto = instalar.resultado_pruebas(0, salida)
        # Avisan las de MariaDB y reset; las de Windows y openssl no
        self.assertTrue(texto.startswith("3 pruebas saltadas: "))
        self.assertIn("no conectan con la BD", texto)
        self.assertNotIn("todas bien", texto)

    def test_el_resumen_cuenta_las_saltadas(self):
        instalador = instalar.Instalador()
        salida_unittest = subprocess.CompletedProcess([], 0, None, _saltadas(250))
        with mock.patch.object(instalar.subprocess, "run", return_value=salida_unittest), \
                mock.patch("sys.stderr", io.StringIO()):
            self._salida(instalador.probar, instalar.Arch())
        resumen = self._salida(instalador.resumen, instalar.Arch())
        self.assertIn("Pruebas: 250 pruebas saltadas", resumen)


@unittest.skipIf(sys.platform == "win32", instalar.SOLO_ARCH_Y_MAC)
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
