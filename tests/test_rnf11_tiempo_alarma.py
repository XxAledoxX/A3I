"""RNF-11: una alarma se ve en menos de 2 segundos desde que se guarda la lectura.

La prueba con BD mete la lectura con a3i_simulador y mide hasta que el aviso
sale en la cabecera. Va en una transacción que se deshace al acabar.

    python -m unittest -v tests.test_rnf11_tiempo_alarma
"""

import os
import time
import unittest
from datetime import datetime
from decimal import Decimal
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app import config
from app.controller import controlador_alertas
from app.controller.controlador_alertas import ControladorAlertas
from app.model import repositorio
from app.view.ventana_principal import VentanaPrincipal
from tests.bd import PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

SEGUNDOS_MAXIMOS = 2


def alerta(variable: str, tipo: str, estado: str = "pendiente") -> dict:
    return {
        "id_alerta": hash((variable, tipo, estado)) % 10000, "variable": variable,
        "unidad": "", "sector": "cientifico", "tipo": tipo, "estado": estado,
        "valor": Decimal(1), "fecha_hora": datetime(2026, 11, 28, 12, 0),
        "valor_alarma": None, "fecha_alarma": None, "minimo_normal": None,
        "maximo_normal": None, "encargado": None, "fecha_asignacion": None,
        "fecha_terminada": None, "motivo_devolucion": None, "revisor": None,
        "fecha_resolucion": None,
    }


def esperar(condicion, segundos: float) -> bool:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        app.processEvents()
        if condicion():
            return True
        time.sleep(0.01)
    return False


class PruebasAviso(unittest.TestCase):
    def setUp(self):
        self.ventana = VentanaPrincipal("cientificos", "empleado")

    def test_oculto_sin_alarmas(self):
        self.ventana.mostrar_alarmas([])
        self.assertTrue(self.ventana.aviso_alarma.isHidden())

    def test_nombres_de_las_variables(self):
        self.ventana.mostrar_alarmas(["caudal", "llama"])
        self.assertFalse(self.ventana.aviso_alarma.isHidden())
        self.assertEqual(self.ventana.aviso_alarma.text(),
                         "Alarma: Caudal de agua, Detector de llama")

    def test_lleva_a_avisos_y_alarmas(self):
        self.ventana.ir_a_alertas()
        self.assertIs(self.ventana.paginas.currentWidget(), self.ventana.alertas)


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.ventana = VentanaPrincipal("cientificos", "empleado")
        self.repositorio = mock.patch.object(controlador_alertas, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.controlador = ControladorAlertas(self.ventana.alertas, 7)
        self.addCleanup(self.controlador.parar)
        self.recibidas = []
        self.controlador.alarmas_activas.connect(self.recibidas.append)

    def test_refresco_cada_segundo(self):
        self.assertEqual(self.controlador.temporizador.interval(),
                         config.SEGUNDOS_REFRESCO_ALERTAS * 1000)
        self.assertLess(config.SEGUNDOS_REFRESCO_ALERTAS, SEGUNDOS_MAXIMOS)

    def test_solo_alarmas_sin_resolver(self):
        self.repositorio.alertas_usuario.return_value = [
            alerta("caudal", "alarma"), alerta("calidad_aire", "aviso"),
            alerta("llama", "alarma", "en_curso"), alerta("humedad_ambiente", "alarma", "resuelta"),
        ]
        self.controlador.iniciar()
        self.assertTrue(esperar(lambda: self.recibidas, 2))
        self.assertEqual(self.recibidas[-1], ["caudal", "llama"])


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasTiempo(PruebaConTransaccion):
    def setUp(self):
        super().setUp()
        cuenta = repositorio.buscar_por_login("cientifico1")
        self.id_caudal = next(v["id_variable"] for v in repositorio.variables_simulador()
                              if v["nombre"] == "caudal")
        parche = mock.patch.object(repositorio, "_perfil_conectado", "cientificos")
        parche.start()
        self.addCleanup(parche.stop)

        self.ventana = VentanaPrincipal("cientificos", "empleado")
        self.controlador = ControladorAlertas(self.ventana.alertas, cuenta["id_usuario"])
        self.controlador.alarmas_activas.connect(self.ventana.mostrar_alarmas)
        self.addCleanup(self.controlador.parar)
        self.cargadas = []
        self.controlador.datos_recibidos.connect(lambda: self.cargadas.append(True))
        self.controlador.iniciar()
        self.assertTrue(esperar(lambda: self.cargadas, 2))

    def _con_alarma_de_caudal(self) -> bool:
        return "Caudal de agua" in self.ventana.aviso_alarma.text()

    def test_alarma_en_menos_de_2_segundos(self):
        if self._con_alarma_de_caudal():
            self.skipTest("Ya había una alarma de caudal activa: haz el reset de la BD")
        inicio = time.monotonic()
        repositorio.insertar_lectura(self.id_caudal, 5.0)
        self.assertTrue(esperar(self._con_alarma_de_caudal, SEGUNDOS_MAXIMOS))
        segundos = time.monotonic() - inicio
        self.assertLess(segundos, SEGUNDOS_MAXIMOS)
        print(f"\nRNF-11: alarma en pantalla en {segundos:.2f} s")


if __name__ == "__main__":
    unittest.main()
