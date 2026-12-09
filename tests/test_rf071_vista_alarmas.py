"""RF-071: pantalla «Puertas y accesos» con las alarmas de acceso.

No usan BD: la vista recibe alarmas inventadas con las columnas de
alarmas_acceso y el controlador se prueba con el repositorio simulado.

    python -m unittest -v tests.test_rf071_vista_alarmas
"""

import os
import time
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.controller import controlador_alarmas_acceso
from app.controller.controlador_alarmas_acceso import ControladorAlarmasAcceso
from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.ventana_principal import VentanaPrincipal
from app.view.vista_alarmas_acceso import VistaAlarmasAcceso

app = QApplication.instance() or QApplication([])


def alarma(id_alarma: int, tipo: str = "acceso_denegado", prioridad: str = "media",
           atendida_por: str | None = None) -> dict:
    return {"id_alarma": id_alarma, "tipo": tipo, "prioridad": prioridad,
            "dispositivo": "barrera", "sector": "general",
            "usuario": "jefesector_seg" if tipo == "acceso_denegado" else None,
            "detalle": "El permiso ha caducado", "fecha": datetime(2026, 12, 10, 9, 30, 0),
            "atendida_por": atendida_por,
            "fecha_atendida": datetime(2026, 12, 10, 9, 45) if atendida_por else None}


def _esperar(condicion, segundos: float = 2) -> bool:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        app.processEvents()
        if condicion():
            return True
    return False


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaAlarmasAcceso("Puertas y accesos")
        self.atendidas = []
        self.vista.atender_pedido.connect(self.atendidas.append)

    def test_vacia(self):
        self.vista.mostrar_alarmas([])
        self.assertFalse(self.vista.vacia.isHidden())

    def test_tarjetas(self):
        self.vista.mostrar_alarmas([alarma(2, "barrera_fallo", "alta"), alarma(1)])
        alta, media = self.vista.tarjetas
        self.assertEqual(alta.titulo.text(), "Barrera en fallo")
        self.assertEqual(alta.estado.text(), "Prioridad alta")
        self.assertEqual(alta.estado.property("estado"), "alarma")
        self.assertEqual(media.estado.property("estado"), "aviso")
        self.assertEqual(media.datos.text(),
                         "10/12/2026 09:30:00 · Barrera · Sector 1 · General · por jefesector_seg")
        self.assertTrue(self.vista.vacia.isHidden())

    def test_atender(self):
        self.vista.mostrar_alarmas([alarma(7)])
        self.vista.tarjetas[0].boton.click()
        self.assertEqual(self.atendidas, [7])

    def test_atendida_sin_boton(self):
        self.vista.mostrar_alarmas([alarma(1), alarma(2, atendida_por="jefe_seg")])
        atendida = self.vista.tarjetas[1]
        self.assertIsNone(atendida.boton)
        self.assertEqual(atendida.estado.text(), "Atendida por jefe_seg a las 09:45")
        self.assertEqual(self.vista.pendientes(), 1)

    def test_no_rehace_si_no_cambia(self):
        self.vista.mostrar_alarmas([alarma(1)])
        tarjeta = self.vista.tarjetas[0]
        self.vista.mostrar_alarmas([alarma(1)], "10:00:05")
        self.assertIs(self.vista.tarjetas[0], tarjeta)
        self.assertEqual(self.vista.actualizado.text(), "Última actualización 10:00:05")


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.vista = VistaAlarmasAcceso("Puertas y accesos")
        self.repositorio = mock.patch.object(controlador_alarmas_acceso, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.repositorio.alarmas_acceso.return_value = [alarma(1)]
        self.controlador = ControladorAlarmasAcceso(self.vista, 4)
        self.addCleanup(self.controlador.parar)

    def test_pide_las_alarmas(self):
        self.controlador.iniciar()
        self.assertTrue(_esperar(lambda: self.vista.tarjetas))
        self.repositorio.alarmas_acceso.assert_called_with(4)

    def test_atender_y_recargar(self):
        self.controlador.iniciar()
        _esperar(lambda: self.vista.tarjetas)
        self.repositorio.alarmas_acceso.return_value = [alarma(1, atendida_por="jefe_seg")]
        self.vista.tarjetas[0].boton.click()
        self.repositorio.atender_alarma_acceso.assert_called_once_with(4, 1)
        self.assertTrue(_esperar(lambda: self.vista.pendientes() == 0))

    def test_ya_atendida_por_otro(self):
        self.repositorio.atender_alarma_acceso.side_effect = ErrorRegla("La alarma ya está atendida")
        self.controlador.atender(1)
        self.assertEqual(self.vista.mensaje.text(), "La alarma ya está atendida")

    def test_sin_conexion(self):
        self.repositorio.atender_alarma_acceso.side_effect = ErrorBaseDatos()
        self.controlador.atender(1)
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_SIN_CONEXION)


class PruebasVentana(unittest.TestCase):
    def test_solo_seguridad(self):
        self.assertIsInstance(VentanaPrincipal("seguridad", "empleado").alarmas_acceso,
                              VistaAlarmasAcceso)
        self.assertIsNone(VentanaPrincipal("cientificos", "jefe_perfil").alarmas_acceso)
        self.assertIsNone(VentanaPrincipal("tech", "jefe_perfil").alarmas_acceso)


if __name__ == "__main__":
    unittest.main()
