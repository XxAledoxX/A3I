"""RF-060: pruebas que faltaban del bloque de actuadores y bandas (RF-046 a RF-059).

Las de BD usan la BD de prueba recién reseteada (./db/reset_db.sh), se saltan
si MariaDB no está disponible y van en una transacción que se deshace al
acabar. La hora se mueve con _reloj (SET timestamp en la sesión), sin esperar.
Las demás no usan BD y van con Qt sin pantalla.

    python -m unittest -v tests.test_rf060_actuadores
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from app.controller import controlador_login
from app.controller.controlador_login import ControladorLogin
from app.controller.controlador_panel import ControladorPanel
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.model.usuario import Usuario
from app.view.vista_actuadores import VistaActuadores
from tests.bd import PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

# Valor de espera_consigna_s en db/017_actuadores.sql
ESPERA_S = 20

ACTUADORES = ("barrera", "camara", "bomba_agua", "humidificador", "turbina")

SI = "acepta"
NO = "No puedes manejar este actuador"
SIN_PERMISO = "sin permiso para llamarlo"

# fijar_consigna de cada usuario de prueba en cada actuador (apartado 5 de Reglas-acceso.pdf).
# Barrera y cámara no tienen bandas, pero «Este actuador no se maneja desde aquí» no se
# alcanza: solo Científicos llama a fijar_consigna y no puede manejar las del sector general
ACCESO = {
    "cientifico1": {"barrera": NO, "camara": NO, "bomba_agua": SI, "humidificador": SI,
                    "turbina": NO},
    "cientifico2": {"barrera": NO, "camara": NO, "bomba_agua": NO, "humidificador": NO,
                    "turbina": SI},
    "jefesector_cien": {"barrera": NO, "camara": NO, "bomba_agua": SI, "humidificador": SI,
                        "turbina": NO},
    "subjefe_cien": {"barrera": NO, "camara": NO, "bomba_agua": SI, "humidificador": SI,
                     "turbina": NO},
    "jefe_cien": {"barrera": NO, "camara": NO, "bomba_agua": SI, "humidificador": SI,
                  "turbina": SI},
    "seguridad1": dict.fromkeys(ACTUADORES, SIN_PERMISO),
    "tech1": dict.fromkeys(ACTUADORES, SIN_PERMISO),
}


class _ConUsuarios(PruebaConTransaccion):
    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login) for login in ACCESO}
        self.cuentas["jefe_seg"] = repositorio.buscar_por_login("jefe_seg")
        self.segundos = 0
        self._reloj(0)

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _fijar(self, login: str, nombre: str, consigna: int) -> None:
        with self._como(login):
            repositorio.fijar_consigna(self._id(login), nombre, consigna)

    def _resultado(self, login: str, nombre: str, consigna: int) -> str:
        """SI, el mensaje de la regla o SIN_PERMISO si no puede ni llamarlo."""
        try:
            self._fijar(login, nombre, consigna)
        except ErrorRegla as error:
            return str(error)
        except ErrorBaseDatos:
            return SIN_PERMISO
        return SI

    def _pasar(self, segundos: int) -> None:
        self.segundos += segundos
        self._reloj(self.segundos)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasTablaAcceso(_ConUsuarios):

    def test_fijar_consigna(self):
        for login, fila in ACCESO.items():
            for nombre, esperado in fila.items():
                with self.subTest(login=login, actuador=nombre):
                    # Pasa la espera de la orden anterior al mismo actuador
                    self._pasar(ESPERA_S + 1)
                    # 0 es donde están todos tras el reset: la orden no los mueve
                    self.assertEqual(self._resultado(login, nombre, 0), esperado)

    def test_actuadores_restringibles(self):
        for login, fila in ACCESO.items():
            with self.subTest(login=login), self._como(login):
                if SIN_PERMISO in fila.values():
                    with self.assertRaises(ErrorBaseDatos) as error:
                        repositorio.actuadores_restringibles(self._id(login))
                    self.assertNotIsInstance(error.exception, ErrorRegla)
                    continue
                nombres = {f["nombre"] for f in
                           repositorio.actuadores_restringibles(self._id(login))}
                self.assertEqual(nombres, {n for n, r in fila.items() if r == SI})


# Bandas de db/017_actuadores.sql
QUIEN_MANEJA = {"turbina": "jefe_cien", "bomba_agua": "cientifico1",
                "humidificador": "cientifico1"}
MENSAJE_PROHIBIDA = "Consigna en banda prohibida"
MENSAJE_RESTRINGIDA = "La banda restringida necesita una solicitud autorizada"
MENSAJE_AUTORIDAD = "No tienes autoridad para decidir esta solicitud"
# Valor de plazo_inicio_min en db/010_solicitudes.sql
PLAZO_INICIO_MIN = 60
DURACION_MIN = 30


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasLimites(_ConUsuarios):

    def test_cero_se_acepta(self):
        for nombre, login in QUIEN_MANEJA.items():
            with self.subTest(actuador=nombre):
                self.assertEqual(self._resultado(login, nombre, 0), SI)

    def test_cien_es_prohibida(self):
        for nombre, login in QUIEN_MANEJA.items():
            with self.subTest(actuador=nombre):
                self.assertEqual(self._resultado(login, nombre, 100), MENSAJE_PROHIBIDA)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasEsperaPorActuador(_ConUsuarios):

    def test_otro_actuador_no_espera(self):
        self._fijar("cientifico1", "bomba_agua", 0)
        self._pasar(1)
        self.assertEqual(self._resultado("cientifico1", "humidificador", 0), SI)

    def test_otro_usuario_con_el_mismo_actuador_espera(self):
        self._fijar("cientifico1", "bomba_agua", 0)
        self._pasar(5)
        self.assertEqual(self._resultado("jefe_cien", "bomba_agua", 0),
                         f"Espera {ESPERA_S - 5} s antes de dar otra orden")
        self._pasar(ESPERA_S - 5)
        self.assertEqual(self._resultado("jefe_cien", "bomba_agua", 0), SI)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasPermisos(_ConUsuarios):

    def setUp(self):
        super().setUp()
        with self._como("jefe_cien"):
            self.bomba = next(f["id_dispositivo"] for f in
                              repositorio.actuadores_restringibles(self._id("jefe_cien"))
                              if f["nombre"] == "bomba_agua")

    def _pedir(self) -> int:
        with self._como("cientifico1"):
            return repositorio.crear_accion_restringida(
                self._id("cientifico1"), self.bomba, 90, "normal", "Prueba", DURACION_MIN)

    def _aprobar(self, login: str, id_solicitud: int) -> None:
        with self._como(login):
            repositorio.aprobar_solicitud(self._id(login), id_solicitud)

    def _error(self, funcion, login: str, *argumentos) -> str:
        with self._como(login), self.assertRaises(ErrorRegla) as error:
            funcion(self._id(login), *argumentos)
        return str(error.exception)

    def test_no_pueden_aprobarla(self):
        id_solicitud = self._pedir()
        for login in ("jefesector_cien", "cientifico2", "jefe_seg"):
            with self.subTest(login=login):
                with self._como(login):
                    pendientes = [f["id_solicitud"] for f in
                                  repositorio.por_aprobar(self._id(login))]
                self.assertNotIn(id_solicitud, pendientes)
                self.assertEqual(self._error(repositorio.aprobar_solicitud, login,
                                             id_solicitud), MENSAJE_AUTORIDAD)
        # Sigue pendiente: la puede aprobar quien sí tiene autoridad
        self._aprobar("jefe_cien", id_solicitud)

    def test_con_el_permiso_cerrado(self):
        id_solicitud = self._pedir()
        self._aprobar("jefe_cien", id_solicitud)
        with self._como("cientifico1"):
            repositorio.iniciar_permiso(self._id("cientifico1"), id_solicitud)
            repositorio.cerrar_permiso(self._id("cientifico1"), id_solicitud, "Ya no hace falta")
        self.assertEqual(self._resultado("cientifico1", "bomba_agua", 90), MENSAJE_RESTRINGIDA)

    def test_aprobado_que_caduca_sin_iniciarse(self):
        id_solicitud = self._pedir()
        self._aprobar("jefe_cien", id_solicitud)
        # Caduca cuando NOW() pasa de fecha_caducidad: en el segundo exacto aún se puede iniciar
        self._pasar(PLAZO_INICIO_MIN * 60 + 1)
        self.assertEqual(self._error(repositorio.iniciar_permiso, "cientifico1", id_solicitud),
                         "El permiso ha caducado")
        self.assertEqual(self._resultado("cientifico1", "bomba_agua", 90), MENSAJE_RESTRINGIDA)



class PruebasConexionPerdida(unittest.TestCase):
    """controlador_login avisa a la vista de actuadores; el login y el refresco se simulan."""

    def setUp(self):
        usuario = Usuario(id_usuario=1, nombre="Lucía Herrera", login="cientifico1",
                          perfil="cientificos", nivel=2, rango="empleado")
        mock.patch.object(controlador_login.autenticacion, "autenticar",
                          return_value=usuario).start()
        # Sin hilo de refresco: error_conexion solo llega cuando lo emite la prueba
        mock.patch.object(ControladorPanel, "iniciar").start()
        self.sin_conexion = mock.patch.object(VistaActuadores, "sin_conexion").start()
        self.addCleanup(mock.patch.stopall)
        self.controlador = ControladorLogin()
        self.controlador.iniciar_sesion("cientifico1", "Cientifico1.Prueba")
        self.addCleanup(self._cerrar)

    def _cerrar(self) -> None:
        if self.controlador.ventana_principal is not None:
            self.controlador.cerrar_sesion()
        self.controlador.ventana_login.close()
        self.controlador.ventana_login.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_conexion_perdida_llega_a_los_actuadores(self):
        self.assertIsNotNone(self.controlador.ventana_principal.actuadores)
        self.sin_conexion.assert_not_called()
        self.controlador.controlador_panel.error_conexion.emit()
        self.sin_conexion.assert_called_once_with()

    def test_los_datos_no_la_llaman(self):
        self.controlador.controlador_panel.datos_recibidos.emit()
        self.sin_conexion.assert_not_called()


if __name__ == "__main__":
    unittest.main()
