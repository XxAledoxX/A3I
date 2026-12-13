"""RF-065 y RF-069: botones de la barrera y controles de la cámara en el panel.

No usan BD: el controlador se prueba con el repositorio simulado. Lo de la
BD está en test_rf069_barrera.py y test_rf065_camara.py.

    python -m unittest -v tests.test_rf069_pantalla_seguridad
"""

import os
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.controller import controlador_seguridad
from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.controller.controlador_seguridad import MENSAJE_SIN_ACCESOS, ControladorSeguridad
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.dialogo_accesos import DialogoAccesos
from app.view.panel_seguridad import PanelSeguridad

app = QApplication.instance() or QApplication([])

CAMARA = {"nombre": "camara", "estado": "operativo", "giro": -20, "inclinacion": 10,
          "zoom": 2, "fecha_cambio": None}
ACCESO = {"id_solicitud": 12, "solicitante": "Marcos Ibáñez", "login": "seguridad1",
          "perfil": "seguridad", "sector": "critico", "fase": "autorizada",
          "fecha_limite": datetime(2026, 12, 9, 17, 30)}


def barrera(consigna: int, posicion: int, movimiento: str = "inmovil") -> dict:
    return {"nombre": "barrera", "sector": "general", "posicion": posicion,
            "movimiento": movimiento, "estado": "operativo", "consigna": consigna}


class PruebasTarjetas(unittest.TestCase):
    def setUp(self):
        self.panel = PanelSeguridad("Cámaras")
        # Las lambdas no capturan self: si no, panel y prueba quedan en un ciclo
        # que Python libera al salir, cuando Qt ya no está, y se cae
        abrir, cerrar, mover = self.abrir, self.cerrar, self.mover = [], [], []
        self.panel.barrera.abrir_pedido.connect(lambda: abrir.append(True))
        self.panel.barrera.cerrar_pedido.connect(lambda: cerrar.append(True))
        self.panel.camara.mover_pedido.connect(lambda *v: mover.append(v))

    def test_sin_datos_no_se_pulsa(self):
        self.assertFalse(self.panel.barrera.boton.isEnabled())
        self.assertFalse(self.panel.camara.boton_mover.isEnabled())

    def test_cerrada_abre(self):
        self.panel.mostrar_actuadores([barrera(0, 0)])
        self.assertEqual(self.panel.barrera.boton.text(), "Abrir barrera")
        self.panel.barrera.boton.click()
        self.assertEqual((self.abrir, self.cerrar), ([True], []))

    def test_abriendose_ya_cierra(self):
        self.panel.mostrar_actuadores([barrera(100, 0, "en_movimiento")])
        self.assertEqual(self.panel.barrera.posicion.text(), "En movimiento")
        self.assertEqual(self.panel.barrera.boton.text(), "Cerrar barrera")
        self.panel.barrera.boton.click()
        self.assertEqual((self.abrir, self.cerrar), ([], [True]))

    def test_camara(self):
        self.panel.camara.mostrar_camara(CAMARA)
        self.assertEqual(self.panel.camara.orientacion.text(),
                         "Giro -20° · Inclinación 10° · Zoom 2x")
        self.panel.camara.zoom.setValue(4)
        self.panel.camara.boton_mover.click()
        self.assertEqual(self.mover, [(-20, 10, 4)])

    def test_limites_de_los_controles(self):
        camara = self.panel.camara
        self.assertEqual((camara.giro.minimum(), camara.giro.maximum()), (-90, 90))
        self.assertEqual((camara.inclinacion.minimum(), camara.inclinacion.maximum()), (-30, 30))
        self.assertEqual((camara.zoom.minimum(), camara.zoom.maximum()), (1, 4))

    def test_dialogo_de_accesos(self):
        dialogo = DialogoAccesos(None, [ACCESO, dict(ACCESO, id_solicitud=13)])
        self.assertEqual(dialogo.lista.item(0).text(),
                         "Marcos Ibáñez (seguridad1) · Sector 3 · Crítico · hasta las 17:30")
        self.assertEqual(dialogo.elegido(), 12)
        dialogo.lista.setCurrentRow(1)
        self.assertEqual(dialogo.elegido(), 13)


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.panel = PanelSeguridad("Cámaras")
        self.repositorio = mock.patch.object(controlador_seguridad, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.repositorio.estado_camara.return_value = CAMARA
        self.repositorio.accesos_autorizados.return_value = [ACCESO]
        # Como en PruebasTarjetas: la lambda no captura self
        refrescos = self.refrescos = []
        self.controlador = ControladorSeguridad(self.panel, 5,
                                                lambda: refrescos.append(True))

    def test_carga_la_camara(self):
        self.repositorio.estado_camara.assert_called_with(5)
        self.assertEqual(self.panel.camara.giro.value(), -20)

    def test_abrir_con_el_permiso_elegido(self):
        with mock.patch.object(self.panel, "elegir_acceso", return_value=12) as elegir:
            self.controlador.abrir()
        elegir.assert_called_once_with([ACCESO])
        self.repositorio.abrir_barrera.assert_called_once_with(5, 12)
        self.assertEqual(self.refrescos, [True])

    def test_abrir_cancelado(self):
        with mock.patch.object(self.panel, "elegir_acceso", return_value=None):
            self.controlador.abrir()
        self.repositorio.abrir_barrera.assert_not_called()

    def test_sin_accesos(self):
        self.repositorio.accesos_autorizados.return_value = []
        with mock.patch.object(self.panel, "elegir_acceso") as elegir:
            self.controlador.abrir()
        elegir.assert_not_called()
        self.assertEqual(self.panel.mensaje.text(), MENSAJE_SIN_ACCESOS)
        self.assertFalse(self.panel.mensaje.isHidden())

    def test_error_de_la_bd(self):
        self.repositorio.abrir_barrera.side_effect = ErrorRegla("La barrera ya está abierta")
        with mock.patch.object(self.panel, "elegir_acceso", return_value=12):
            self.controlador.abrir()
        self.assertEqual(self.panel.mensaje.text(), "La barrera ya está abierta")
        self.assertEqual(self.refrescos, [])

    def test_cerrar(self):
        self.controlador.cerrar()
        self.repositorio.cerrar_barrera.assert_called_once_with(5)
        self.assertEqual(self.refrescos, [True])
        self.assertTrue(self.panel.mensaje.isHidden())

    def test_sin_conexion(self):
        self.repositorio.cerrar_barrera.side_effect = ErrorBaseDatos()
        self.controlador.cerrar()
        self.assertEqual(self.panel.mensaje.text(), MENSAJE_SIN_CONEXION)

    def test_mover_y_recargar(self):
        self.repositorio.estado_camara.return_value = dict(CAMARA, giro=45)
        self.controlador.mover(45, 10, 2)
        self.repositorio.mover_camara.assert_called_once_with(5, 45, 10, 2)
        self.assertEqual(self.panel.camara.giro.value(), 45)


if __name__ == "__main__":
    unittest.main()
