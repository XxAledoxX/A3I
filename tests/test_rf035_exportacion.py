"""RF-035: exportación del histórico a CSV.

No usan BD: se exportan filas inventadas con las columnas de
historico_lecturas a una carpeta temporal.

    python -m unittest -v tests.test_rf035_exportacion
"""

import csv
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.controller import controlador_historico
from app.controller.controlador_historico import ControladorHistorico
from app.model import exportacion
from app.view import vista_historico
from app.view.vista_historico import VistaHistorico

app = QApplication.instance() or QApplication([])

VARIABLES = [
    {"variable": "caudal", "unidad": "L/min",
     "minimo_normal": Decimal(8), "maximo_normal": Decimal(15)},
    {"variable": "llama", "unidad": "", "minimo_normal": None, "maximo_normal": None},
]
INICIO = datetime(2026, 11, 20, 10, 0)


def filas(n: int = 3, maximo: str = "12.5") -> list[dict]:
    return [{
        "fecha_hora": INICIO + timedelta(hours=i), "valor_medio": Decimal("11.20"),
        "valor_minimo": Decimal("10.00"), "valor_maximo": Decimal(maximo), "lecturas": 12,
    } for i in range(n)]


def leer(ruta: Path) -> list[list[str]]:
    with open(ruta, newline="", encoding="utf-8-sig") as archivo:
        return list(csv.reader(archivo, delimiter=";"))


class PruebasArchivo(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "historico.csv"

    def test_columnas_y_valores(self):
        exportacion.exportar_historico(self.ruta, "caudal", "L/min", filas(2))
        contenido = leer(self.ruta)
        self.assertEqual(contenido[0], ["fecha_hora", "media (L/min)", "minimo (L/min)",
                                        "maximo (L/min)", "lecturas"])
        self.assertEqual(contenido[1], ["2026-11-20 10:00:00", "11,20", "10,00", "12,50", "12"])
        self.assertEqual(len(contenido), 3)

    def test_bom_para_excel(self):
        exportacion.exportar_historico(self.ruta, "caudal", "L/min", filas(1))
        self.assertTrue(self.ruta.read_bytes().startswith(b"\xef\xbb\xbf"))

    def test_llama(self):
        exportacion.exportar_historico(self.ruta, "llama", "", filas(1, maximo="1"))
        self.assertEqual(leer(self.ruta), [["fecha_hora", "fuego", "lecturas"],
                                           ["2026-11-20 10:00:00", "Sí", "12"]])

    def test_sin_filas_solo_cabecera(self):
        exportacion.exportar_historico(self.ruta, "caudal", "L/min", [])
        self.assertEqual(len(leer(self.ruta)), 1)


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaHistorico("Histórico")
        self.rutas = []
        self.vista.exportacion_pedida.connect(self.rutas.append)
        self.vista.poner_variables(VARIABLES)

    def _dialogo(self, ruta: str):
        return mock.patch.object(vista_historico.QFileDialog, "getSaveFileName",
                                 return_value=(ruta, "CSV (*.csv)"))

    def test_boton_solo_con_datos(self):
        self.assertFalse(self.vista.boton_exportar.isEnabled())
        self.vista.mostrar_historico(filas())
        self.assertTrue(self.vista.boton_exportar.isEnabled())
        self.vista.pedir_consulta()
        self.assertFalse(self.vista.boton_exportar.isEnabled())

    def test_pide_la_ruta_y_añade_csv(self):
        with self._dialogo("/tmp/datos"):
            self.vista.pedir_exportacion()
        self.assertEqual(self.rutas, ["/tmp/datos.csv"])

    def test_cancelar(self):
        with self._dialogo(""):
            self.vista.pedir_exportacion()
        self.assertEqual(self.rutas, [])


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.vista = VistaHistorico("Histórico")
        repositorio = mock.patch.object(controlador_historico, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        repositorio.ultimas_lecturas.return_value = VARIABLES
        repositorio.historico_lecturas.return_value = filas()
        self.controlador = ControladorHistorico(self.vista, 7)
        self.vista.abierta.emit()
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)

    def test_exporta_lo_que_se_ve(self):
        ruta = self.carpeta / "caudal.csv"
        self.vista.exportacion_pedida.emit(str(ruta))
        self.assertEqual(len(leer(ruta)), 4)
        self.assertEqual(self.vista.mensaje.text(), "Histórico exportado a caudal.csv.")

    def test_no_se_puede_guardar(self):
        ruta = self.carpeta / "no_existe" / "caudal.csv"
        self.vista.exportacion_pedida.emit(str(ruta))
        self.assertEqual(self.vista.mensaje.text(), controlador_historico.MENSAJE_NO_GUARDADO)
        self.assertEqual(self.vista.mensaje.property("tipo"), "error")


if __name__ == "__main__":
    unittest.main()
