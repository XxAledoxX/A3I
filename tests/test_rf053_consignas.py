"""RF-053: envío de consignas a los actuadores de Científicos.

Las de BD usan la BD de prueba (./db/reset_db.sh), se saltan si MariaDB no
está disponible y van en una transacción que se deshace al acabar. Las de la
vista y el controlador no usan BD. Van con Qt sin pantalla.

    python -m unittest -v tests.test_rf053_consignas
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from app.controller.controlador_actuadores import ControladorActuadores
from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.indicador_actuador import tramos
from app.view.vista_actuadores import VistaActuadores
from tests.bd import PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])


def actuador(nombre: str = "turbina", posicion: int = 20, consigna: int = 60) -> dict:
    return {"nombre": nombre, "sector": "critico", "posicion": posicion, "consigna": consigna,
            "movimiento": "inmovil", "estado": "operativo", "velocidad": 2,
            "max_normal": 70, "max_restringida": 90}


def _borrar(widget) -> None:
    widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


class PruebasTramos(unittest.TestCase):
    def test_sube(self):
        self.assertEqual(tramos(20, 60), (20, 20, 60))

    def test_baja(self):
        self.assertEqual(tramos(60, 30), (30, 30, 60))

    def test_igual(self):
        self.assertEqual(tramos(40, 40), (40, 40, 40))

    def test_extremos(self):
        self.assertEqual(tramos(0, 100), (0, 0, 100))
        self.assertEqual(tramos(100, 0), (0, 0, 100))


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("cientifico1", "jefe_cien", "seguridad1", "tech1")}

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado",
                                 self.cuentas[login]["perfil"])

    def _fijar(self, login: str, dispositivo: str, consigna: int) -> None:
        with self._como(login):
            repositorio.fijar_consigna(self._id(login), dispositivo, consigna)

    def _error(self, login: str, dispositivo: str, consigna: int) -> str:
        with self.assertRaises(ErrorRegla) as error:
            self._fijar(login, dispositivo, consigna)
        return str(error.exception)

    def _actuador(self, login: str, nombre: str) -> dict:
        with self._como(login):
            filas = repositorio.estado_actuadores(self._id(login))
        return next(f for f in filas if f["nombre"] == nombre)

    def test_cientifico_pone_la_bomba(self):
        self._fijar("cientifico1", "bomba_agua", 50)
        fila = self._actuador("cientifico1", "bomba_agua")
        self.assertEqual((fila["consigna"], fila["movimiento"]), (50, "en_movimiento"))

    def test_misma_consigna_que_la_posicion_queda_inmovil(self):
        posicion = self._actuador("cientifico1", "bomba_agua")["posicion"]
        self._fijar("cientifico1", "bomba_agua", posicion)
        self.assertEqual(self._actuador("cientifico1", "bomba_agua")["movimiento"], "inmovil")

    def test_cientifico_no_maneja_la_turbina(self):
        self.assertEqual(self._error("cientifico1", "turbina", 50),
                         "No puedes manejar este actuador")

    def test_jefe_de_perfil_maneja_la_turbina(self):
        self._fijar("jefe_cien", "turbina", 50)
        self.assertEqual(self._actuador("jefe_cien", "turbina")["consigna"], 50)

    # «No se maneja desde aquí» no se alcanza: los actuadores de Científicos tienen bandas
    def test_barrera_rechazada(self):
        self.assertEqual(self._error("cientifico1", "barrera", 50),
                         "No puedes manejar este actuador")

    def test_fuera_de_rango(self):
        for consigna in (101, -1):
            with self.subTest(consigna=consigna):
                self.assertEqual(self._error("cientifico1", "bomba_agua", consigna),
                                 "La consigna tiene que estar entre 0 y 100")
        self.assertEqual(self._actuador("cientifico1", "bomba_agua")["consigna"], 0)

    def test_dispositivo_que_no_existe(self):
        self.assertEqual(self._error("cientifico1", "no_existe", 50), "Actuador no válido")

    def test_sensor_no_es_actuador(self):
        self.assertEqual(self._error("cientifico1", "sensor_interior", 50),
                         "Actuador no válido")

    def test_cuenta_bloqueada(self):
        repositorio.registrar_fallo("cientifico1", 1)
        self.assertEqual(self._error("cientifico1", "bomba_agua", 50), "No autorizado")

    def test_seguridad_y_tech_no_pueden_llamarlo(self):
        for login in ("seguridad1", "tech1"):
            with self.subTest(login=login), self.assertRaises(ErrorBaseDatos) as error:
                self._fijar(login, "bomba_agua", 50)
            # Sin permiso de EXECUTE no llega a las reglas
            self.assertNotIsInstance(error.exception, ErrorRegla)


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, self.vista)
        self.vista.mostrar_actuadores([actuador()])
        self.tarjeta = self.vista.tarjetas["turbina"]
        self.pedidas = []
        self.vista.consigna_pedida.connect(lambda nombre, valor: self.pedidas.append((nombre, valor)))

    def _girar(self, valor: int) -> None:
        self.tarjeta.indicador.rueda.setValue(valor)

    def _enviar(self, acepta: bool) -> None:
        with mock.patch.object(self.vista, "confirmar", return_value=acepta) as confirmar:
            self.tarjeta.enviar.click()
        self.preguntas = [c.args[0] for c in confirmar.call_args_list]

    def test_girar_cambia_la_elegida(self):
        self.assertTrue(self.tarjeta.aviso.isHidden())
        self._girar(65)
        self.assertEqual(self.tarjeta.elegida(), 65)
        self.assertEqual(self.tarjeta.consigna.text(), "Consigna 65 %")
        self.assertFalse(self.tarjeta.aviso.isHidden())

    def test_mas_y_menos(self):
        self.tarjeta.mas.click()
        self.assertEqual(self.tarjeta.elegida(), 61)
        self.tarjeta.menos.click()
        self.tarjeta.menos.click()
        self.assertEqual(self.tarjeta.elegida(), 59)

    def test_el_refresco_no_pisa_un_cambio_sin_enviar(self):
        self._girar(65)
        self.vista.mostrar_actuadores([actuador(posicion=30, consigna=60)])
        self.assertEqual(self.tarjeta.elegida(), 65)
        self.assertEqual(self.tarjeta.posicion.text(), "30 %")
        self.assertFalse(self.tarjeta.aviso.isHidden())

    def test_sin_cambios_sigue_a_la_guardada(self):
        self.vista.mostrar_actuadores([actuador(consigna=45)])
        self.assertEqual(self.tarjeta.elegida(), 45)
        self.assertTrue(self.tarjeta.aviso.isHidden())

    def test_aceptar_emite_la_senal(self):
        self._girar(65)
        self._enviar(True)
        self.assertEqual(self.preguntas, ["¿Poner la turbina al 65 %?"])
        self.assertEqual(self.pedidas, [("turbina", 65)])

    def test_cancelar_no_emite_nada(self):
        self._girar(65)
        self._enviar(False)
        self.assertEqual(self.pedidas, [])
        self.assertFalse(self.tarjeta.aviso.isHidden())

    def test_sin_cambio_enviar_no_hace_nada(self):
        self._enviar(True)
        self.assertEqual(self.preguntas, [])
        self.assertEqual(self.pedidas, [])

    def test_consigna_enviada_quita_sin_enviar(self):
        self._girar(65)
        self.vista.mostrar_error("No puedes manejar este actuador")
        self.vista.consigna_enviada("turbina", 65)
        self.assertEqual(self.tarjeta.guardada, 65)
        self.assertTrue(self.tarjeta.aviso.isHidden())
        self.assertTrue(self.vista.mensaje.isHidden())

    def test_elegir_otra_consigna_oculta_el_error(self):
        otra = actuador("bomba_agua", posicion=80, consigna=80)
        self.vista.mostrar_actuadores([actuador(), otra])
        for cambiar in (lambda: self._girar(65), self.tarjeta.mas.click, self.tarjeta.menos.click,
                        lambda: self.vista.tarjetas["bomba_agua"].indicador.rueda.setValue(70)):
            self.vista.mostrar_error("No puedes manejar este actuador")
            cambiar()
            self.assertTrue(self.vista.mensaje.isHidden())

    def test_el_refresco_no_oculta_el_error(self):
        self.vista.mostrar_error("No puedes manejar este actuador")
        self.vista.mostrar_actuadores([actuador(consigna=45)])
        self.assertFalse(self.vista.mensaje.isHidden())

    def test_mostrar_error(self):
        self.vista.mostrar_error("La consigna tiene que estar entre 0 y 100")
        self.assertFalse(self.vista.mensaje.isHidden())
        self.assertEqual(self.vista.mensaje.text(), "La consigna tiene que estar entre 0 y 100")


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.vista = mock.Mock()
        self.controlador = ControladorActuadores(self.vista, 7, login="cientifico1",
                                                 cuenta_bloqueada=mock.Mock())

    def test_conecta_la_senal(self):
        self.vista.consigna_pedida.connect.assert_called_once_with(self.controlador.enviar)

    @mock.patch.object(repositorio, "fijar_consigna")
    def test_exito(self, fijar):
        self.controlador.enviar("turbina", 60)
        fijar.assert_called_once_with(7, "turbina", 60)
        self.vista.consigna_enviada.assert_called_once_with("turbina", 60)
        self.vista.mostrar_error.assert_not_called()

    @mock.patch.object(repositorio, "fijar_consigna",
                       side_effect=ErrorRegla("No puedes manejar este actuador"))
    def test_error_de_regla(self, _):
        self.controlador.enviar("turbina", 60)
        self.vista.mostrar_error.assert_called_once_with("No puedes manejar este actuador")
        self.vista.consigna_enviada.assert_not_called()

    @mock.patch.object(repositorio, "fijar_consigna",
                       side_effect=ErrorBaseDatos("Error al modificar la base de datos"))
    def test_sin_conexion(self, _):
        self.controlador.enviar("turbina", 60)
        self.vista.mostrar_error.assert_called_once_with(MENSAJE_SIN_CONEXION)
        self.vista.consigna_enviada.assert_not_called()


if __name__ == "__main__":
    unittest.main()
