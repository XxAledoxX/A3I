"""RF-036: criterios de aceptación del panel (HU-09), del histórico (HU-10),
de la exportación (HU-15) y el tiempo del histórico (RNF-12).

Las de BD van en una transacción que se deshace al acabar: las lecturas las
mete a3i_simulador y se leen con el usuario de BD de cientifico1.

    python -m unittest -v tests.test_rf036_panel_historico
"""

import csv
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.model import exportacion, repositorio
from app.view.panel_planta import TarjetaVariable, estado_lectura
from app.view.vista_historico import VistaHistorico
from tests.bd import PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

# RNF-12: una consulta de 30 días se muestra en menos de 3 segundos
SEGUNDOS_MAXIMOS = 3


class _ConCientifico(PruebaConTransaccion):
    def setUp(self):
        super().setUp()
        self.cuenta = repositorio.buscar_por_login("cientifico1")
        self.ids = {v["nombre"]: v["id_variable"] for v in repositorio.variables_simulador()}
        parche = mock.patch.object(repositorio, "_perfil_conectado", "cientificos")
        parche.start()
        self.addCleanup(parche.stop)

    def _ultima(self, variable: str) -> dict:
        lecturas = repositorio.ultimas_lecturas(self.cuenta["id_usuario"])
        return next(x for x in lecturas if x["variable"] == variable)

    def _historico(self, variable: str, dias: float) -> list[dict]:
        hasta = datetime.now() + timedelta(minutes=1)
        return repositorio.historico_lecturas(
            self.cuenta["id_usuario"], variable, hasta - timedelta(days=dias), hasta)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasPanel(_ConCientifico):
    """HU-09: valores actuales con unidad, hora y color según el rango."""

    def test_la_lectura_nueva_llega_al_panel_con_unidad_y_hora(self):
        repositorio.insertar_lectura(self.ids["caudal"], 11.5)
        lectura = self._ultima("caudal")
        self.assertEqual(lectura["valor"], Decimal("11.50"))
        self.assertEqual(lectura["unidad"], "L/min")
        self.assertLess(abs(datetime.now() - lectura["fecha_hora"]), timedelta(minutes=1))

    def test_verde_ambar_y_rojo(self):
        # Caudal 8-15: aviso a menos de 0,7 de un límite
        for valor, estado, color in ((11.5, "normal", "ok"), (8.5, "aviso", "aviso"),
                                     (5.0, "alarma", "alarma")):
            with self.subTest(valor=valor):
                repositorio.insertar_lectura(self.ids["caudal"], valor)
                lectura = self._ultima("caudal")
                self.assertEqual(lectura["estado"], estado)
                self.assertEqual(estado_lectura(lectura)[0], color)

    def test_fuego(self):
        repositorio.insertar_lectura(self.ids["llama"], 1)
        lectura = self._ultima("llama")
        self.assertEqual(lectura["estado"], "alarma")
        self.assertEqual(estado_lectura(lectura), ("alarma", "Fuego detectado"))


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasHistorico(_ConCientifico):
    """HU-10 y RNF-12: la lectura nueva sale en el histórico y 30 días van rápido."""

    def test_la_lectura_nueva_sale_en_el_historico(self):
        repositorio.insertar_lectura(self.ids["caudal"], 5.0)
        filas = self._historico("caudal", 1 / 24)
        self.assertIn(Decimal("5.00"), [f["valor_minimo"] for f in filas])

    def test_30_dias_en_menos_de_3_segundos(self):
        vista = VistaHistorico("Histórico")
        vista.poner_variables(repositorio.ultimas_lecturas(self.cuenta["id_usuario"]))
        inicio = time.perf_counter()
        filas = self._historico("caudal", 30)
        vista.variable_mostrada = "caudal"
        vista.mostrar_historico(filas)
        app.processEvents()
        segundos = time.perf_counter() - inicio
        self.assertGreater(vista.tabla.rowCount(), 0)
        self.assertLess(segundos, SEGUNDOS_MAXIMOS)

    def test_exportar_el_historico_real(self):
        # HU-15: el CSV tiene una fila por tramo, además de la cabecera
        filas = self._historico("caudal", 30)
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "caudal.csv"
            exportacion.exportar_historico(ruta, "caudal", "L/min", filas)
            with open(ruta, newline="", encoding="utf-8-sig") as archivo:
                contenido = list(csv.reader(archivo, delimiter=";"))
        self.assertEqual(len(contenido), len(filas) + 1)


class PruebasVista(unittest.TestCase):
    """Lo que se ve, sin BD."""

    def test_tarjeta_en_ambar(self):
        tarjeta = TarjetaVariable("caudal")
        tarjeta.actualizar({
            "variable": "caudal", "unidad": "L/min", "valor": Decimal("8.5"),
            "fecha_hora": datetime(2026, 11, 28, 12, 0), "minimo_normal": Decimal(8),
            "maximo_normal": Decimal(15), "sector": "cientifico", "estado": "aviso",
        })
        self.assertEqual(tarjeta.estado.property("estado"), "aviso")
        self.assertEqual(tarjeta.estado.text(), "Cerca del límite")

    def test_tabla_ordenable(self):
        vista = VistaHistorico("Histórico")
        vista.poner_variables([{"variable": "caudal", "unidad": "L/min",
                                "minimo_normal": Decimal(8), "maximo_normal": Decimal(15)}])
        inicio = datetime(2026, 11, 28, 10, 0)
        medias = ["12", "9.5", "11"]
        vista.mostrar_historico([{
            "fecha_hora": inicio + timedelta(hours=i), "valor_medio": Decimal(m),
            "valor_minimo": Decimal(m), "valor_maximo": Decimal(m), "lecturas": 12 - i,
        } for i, m in enumerate(medias)])

        def columna(j: int) -> list[str]:
            return [vista.tabla.item(i, j).text() for i in range(vista.tabla.rowCount())]

        self.assertTrue(vista.tabla.isSortingEnabled())
        self.assertEqual(columna(1), ["12 L/min", "9,5 L/min", "11 L/min"])
        vista.tabla.sortItems(1, Qt.AscendingOrder)
        self.assertEqual(columna(1), ["9,5 L/min", "11 L/min", "12 L/min"])
        vista.tabla.sortItems(0, Qt.DescendingOrder)
        self.assertEqual(columna(0)[0], "28/11/2026 12:00")


if __name__ == "__main__":
    unittest.main()
