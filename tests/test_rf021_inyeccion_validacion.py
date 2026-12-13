"""RF-021: inyección SQL y datos no válidos en los procedimientos de la app.

Completan las de RF-014 (login) y RF-079 (solicitudes y permisos). Usan la BD
de prueba (./db/reset_db.sh) y se saltan si MariaDB no está disponible. Van en
una transacción que se deshace al acabar.

    python -m unittest -v tests.test_rf021_inyeccion_validacion
"""

import os
import unittest
from datetime import datetime, timedelta
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.dialogo_avisos import DialogoAvisos, texto_aviso
from tests.bd import LOGINS_PRUEBA, PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

INYECCION = "x'); UPDATE usuario SET nivel = 4; -- "
NUMERO_CON_SQL = "1 OR 1=1"
# Errores de MariaDB: fuera del rango del tipo, dato recortado, no es un número, texto largo
FUERA_DE_RANGO, RECORTADO, NO_ES_NUMERO, TEXTO_LARGO = 1264, 1265, 1366, 1406


class _PruebaConCuentas(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = self._leer_cuentas()

    def _leer_cuentas(self) -> dict[str, dict]:
        return {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}

    def _como(self, login: str, funcion, *argumentos):
        cuenta = self.cuentas[login]
        with mock.patch.object(repositorio, "_perfil_conectado", cuenta["perfil"]):
            return funcion(cuenta["id_usuario"], *argumentos)

    def _rechaza(self, mensaje: str, login: str, funcion, *argumentos) -> None:
        """Lo rechaza una regla del procedimiento."""
        with self.assertRaises(ErrorRegla) as error:
            self._como(login, funcion, *argumentos)
        self.assertEqual(str(error.exception), mensaje)

    def _no_entra(self, codigo: int, login: str, funcion, *argumentos) -> None:
        """Lo rechaza MariaDB porque no cabe en el tipo del parámetro."""
        with self.assertRaises(ErrorBaseDatos) as error:
            self._como(login, funcion, *argumentos)
        self.assertEqual(error.exception.__cause__.args[0], codigo)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasInyeccion(_PruebaConCuentas):
    """El texto se guarda tal cual o se rechaza, y nunca cambia las cuentas."""

    def tearDown(self):
        self.assertEqual(self._leer_cuentas(), self.cuentas)

    def test_motivo_de_la_llama(self):
        self._como("tech2", repositorio.cambiar_estado_llama, "detector_llama", "mantenimiento",
                   INYECCION)
        avisos = self._como("jefe_tech", repositorio.mis_notificaciones)
        self.assertIn(f"En mantenimiento: {INYECCION.strip()}", [a["detalle"] for a in avisos])

    def test_motivo_al_marcar_un_equipo(self):
        id_solicitud = self._como("cientifico1", repositorio.marcar_a_revisar, "bomba_agua",
                                  INYECCION)
        solicitudes = self._como("cientifico1", repositorio.mis_solicitudes)
        motivo = next(s["motivo"] for s in solicitudes if s["id_solicitud"] == id_solicitud)
        self.assertEqual(motivo.strip(), INYECCION.strip())

    def test_motivo_al_devolver_una_alerta(self):
        # Con el SQL concatenado sería un error de sintaxis, no una regla
        with self.assertRaises(ErrorRegla):
            self._como("jefe_cien", repositorio.devolver_alerta, 0, INYECCION)

    def test_nombre_del_dispositivo(self):
        self._rechaza("Actuador no válido", "cientifico1", repositorio.fijar_consigna,
                      INYECCION, 20)
        self._rechaza("No puedes marcar ese equipo", "cientifico1", repositorio.marcar_a_revisar,
                      INYECCION, "Prueba")

    def test_variable_del_historico(self):
        ahora = datetime.now()
        for variable in (INYECCION, "caudal' OR '1'='1"):
            with self.subTest(variable=variable):
                filas = self._como("cientifico1", repositorio.historico_lecturas, variable,
                                   ahora - timedelta(days=1), ahora, 100)
                self.assertEqual(filas, [])

    def test_numeros_con_sql(self):
        casos = (
            ("cientifico1", repositorio.fijar_consigna, "bomba_agua", NUMERO_CON_SQL),
            ("seguridad1", repositorio.mover_camara, NUMERO_CON_SQL, 0, 1),
            ("seguridad1", repositorio.abrir_barrera, NUMERO_CON_SQL),
            ("seguridad1", repositorio.cancelar_solicitud, NUMERO_CON_SQL),
            ("seguridad1", repositorio.iniciar_permiso, NUMERO_CON_SQL),
            ("jefe_seg", repositorio.aprobar_solicitud, NUMERO_CON_SQL),
            ("jefe_seg", repositorio.marcar_notificacion_leida, NUMERO_CON_SQL),
            ("jefe_cien", repositorio.resolver_alerta, NUMERO_CON_SQL),
            ("cientifico1", repositorio.alertas_usuario, NUMERO_CON_SQL),
        )
        for login, funcion, *argumentos in casos:
            with self.subTest(funcion=funcion.__name__):
                self._no_entra(RECORTADO, login, funcion, *argumentos)

    def test_id_de_usuario_con_sql(self):
        with mock.patch.object(repositorio, "_perfil_conectado", "cientificos"):
            with self.assertRaises(ErrorBaseDatos):
                repositorio.ultimas_lecturas(NUMERO_CON_SQL)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasValidacion(_PruebaConCuentas):
    """La BD comprueba los datos aunque no pasen por la pantalla."""

    def _crear(self, motivo: str = "Prueba", duracion=30) -> int:
        sectores = self._como("seguridad1", repositorio.sectores)
        critico = next(s["id_sector"] for s in sectores if s["nombre"] == "critico")
        return self._como("seguridad1", repositorio.crear_solicitud, "acceso_sector", "normal",
                          motivo, critico, duracion, None)

    def test_consigna(self):
        mensaje = "La consigna tiene que estar entre 0 y 100"
        for valor in (-1, 101, 256, None):
            with self.subTest(valor=valor):
                self._rechaza(mensaje, "cientifico1", repositorio.fijar_consigna,
                              "bomba_agua", valor)
        self._no_entra(NO_ES_NUMERO, "cientifico1", repositorio.fijar_consigna,
                       "bomba_agua", "abc")

    def test_duracion(self):
        for valor in (0, -1, 481, None):
            with self.subTest(valor=valor), self.assertRaises(ErrorRegla):
                self._crear(duracion=valor)
        with self.assertRaises(ErrorBaseDatos) as error:
            self._crear(duracion=2 ** 31)
        self.assertEqual(error.exception.__cause__.args[0], FUERA_DE_RANGO)

    def test_motivo_vacio(self):
        for motivo in ("", "   "):
            with self.subTest(motivo=motivo):
                self._rechaza("El motivo es obligatorio", "tech2",
                              repositorio.cambiar_estado_llama, "detector_llama",
                              "mantenimiento", motivo)
                self._rechaza("El motivo es obligatorio", "cientifico1",
                              repositorio.marcar_a_revisar, "bomba_agua", motivo)

    def test_motivo_largo_no_se_recorta(self):
        largo = "a" * 256
        self._no_entra(TEXTO_LARGO, "tech2", repositorio.cambiar_estado_llama,
                       "detector_llama", "mantenimiento", largo)
        self._no_entra(TEXTO_LARGO, "cientifico1", repositorio.marcar_a_revisar,
                       "bomba_agua", largo)
        self._no_entra(TEXTO_LARGO, "jefe_cien", repositorio.devolver_alerta, 0, largo)

    def test_tildes_y_emojis_se_conservan(self):
        motivo = "Señal rara en el sensor ñ 🔥"
        id_solicitud = self._crear(motivo)
        solicitudes = self._como("seguridad1", repositorio.mis_solicitudes)
        self.assertEqual(next(s["motivo"] for s in solicitudes
                              if s["id_solicitud"] == id_solicitud), motivo)

    def test_historico_con_las_fechas_al_reves(self):
        ahora = datetime.now()
        self.assertEqual(self._como("cientifico1", repositorio.historico_lecturas, "caudal",
                                    ahora, ahora - timedelta(days=1), 100), [])


class PruebasAvisoConHtml(unittest.TestCase):
    """No usa BD: el motivo de otra persona no puede cambiar cómo se ve el aviso."""

    def test_el_motivo_se_ve_como_texto(self):
        aviso = {"id_notificacion": 1, "tipo": "cambio_llama",
                 "fecha": datetime(2026, 12, 12, 10, 0), "nombre_afectado": "Tech Dos",
                 "login_afectado": "tech2",
                 "detalle": "En mantenimiento: <b>TODO CORRECTO</b><!--"}
        dialogo = DialogoAvisos(None, [aviso])
        etiqueta = next(e for e in dialogo.filas[1].findChildren(QLabel)
                        if e.text() == texto_aviso(aviso))
        self.assertEqual(etiqueta.textFormat(), Qt.PlainText)


if __name__ == "__main__":
    unittest.main()
