"""RF-047: consulta del estado de los actuadores (sección «Actuadores» de Científicos).

Las de BD usan la BD de prueba (./db/reset_db.sh) y se saltan si MariaDB no
está disponible. Las de la vista y el controlador no usan BD: reciben filas
hechas a mano o una función de datos falsa. Van con Qt sin pantalla.

    python -m unittest -v tests.test_rf047_actuadores
"""

import os
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from app import config
from app.controller.controlador_panel import ControladorPanel
from app.model import repositorio
from app.view.vista_actuadores import MENSAJE_VACIA, TarjetaActuadorPlanta, VistaActuadores
from tests.bd import PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

# Valores de db/017_actuadores.sql: (max_normal, max_restringida, velocidad)
BANDAS = {
    "turbina": (70, 90, 2),
    "bomba_agua": (80, 95, 5),
    "humidificador": (60, 85, 10),
    "barrera": (None, None, 25),
    "camara": (None, None, 25),
}


def actuador(nombre: str, sector: str = "cientifico", **extra) -> dict:
    datos = {
        "nombre": nombre, "sector": sector, "posicion": 0, "movimiento": "inmovil",
        "estado": "operativo", "consigna": 0, "velocidad": 25,
        "max_normal": None, "max_restringida": None,
    }
    datos.update(extra)
    return datos


def esperar(segundos: float) -> None:
    """Deja que Qt procese señales y temporizadores durante un rato."""
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        app.processEvents()
        time.sleep(0.005)


def _borrar(widget) -> None:
    widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasBD(PruebaConTransaccion):

    def _actuadores(self, login: str) -> dict[str, tuple]:
        cuenta = repositorio.buscar_por_login(login)
        with mock.patch.object(repositorio, "_perfil_conectado", cuenta["perfil"]):
            filas = repositorio.estado_actuadores(cuenta["id_usuario"])
        return {f["nombre"]: (f["max_normal"], f["max_restringida"], f["velocidad"])
                for f in filas}

    def _esperado(self, *nombres: str) -> dict[str, tuple]:
        return {nombre: BANDAS[nombre] for nombre in nombres}

    def test_cientifico_ve_bomba_y_humidificador(self):
        self.assertEqual(self._actuadores("cientifico1"),
                         self._esperado("bomba_agua", "humidificador"))

    def test_jefe_de_perfil_ve_tambien_la_turbina(self):
        self.assertEqual(self._actuadores("jefe_cien"),
                         self._esperado("turbina", "bomba_agua", "humidificador"))

    def test_seguridad_ve_barrera_y_camara_sin_bandas(self):
        self.assertEqual(self._actuadores("seguridad1"), self._esperado("barrera", "camara"))

    def test_tech_no_ve_ninguno(self):
        self.assertEqual(self._actuadores("tech1"), {})


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, self.vista)

    def _textos(self, nombre: str) -> dict:
        tarjeta = self.vista.tarjetas[nombre]
        return {
            "titulo": tarjeta.titulo.text(),
            "posicion": tarjeta.posicion.text(),
            "consigna": tarjeta.consigna.text(),
            "movimiento": (tarjeta.movimiento.text(), tarjeta.movimiento.property("estado")),
            "estado": (tarjeta.estado.text(), tarjeta.estado.property("estado")),
        }

    def test_una_tarjeta_por_actuador(self):
        self.vista.mostrar_actuadores([
            actuador("turbina", "critico", posicion=40, consigna=60,
                     movimiento="en_movimiento", max_normal=70, max_restringida=90),
            actuador("humidificador", estado="a_revisar"),
        ])
        self.assertEqual(len(self.vista.findChildren(TarjetaActuadorPlanta)), 2)
        self.assertTrue(self.vista.vacia.isHidden())
        self.assertEqual(self._textos("turbina"), {
            "titulo": "Turbina · Sector 3 · Crítico",
            "posicion": "40 %",
            "consigna": "Consigna 60 %",
            "movimiento": ("En movimiento", "neutro"),
            "estado": ("Operativo", "ok"),
        })
        self.assertEqual(self._textos("humidificador"), {
            "titulo": "Humidificador · Sector 2 · Científico",
            "posicion": "0 %",
            "consigna": "Consigna 0 %",
            "movimiento": ("Inmóvil", "neutro"),
            "estado": ("A revisar", "aviso"),
        })

    def test_el_refresco_actualiza_sin_crear_tarjetas(self):
        self.vista.mostrar_actuadores([actuador("bomba_agua", consigna=80,
                                                movimiento="en_movimiento")])
        tarjeta = self.vista.tarjetas["bomba_agua"]
        self.vista.mostrar_actuadores([actuador("bomba_agua", posicion=80, consigna=80)])
        self.assertIs(self.vista.tarjetas["bomba_agua"], tarjeta)
        self.assertEqual(len(self.vista.findChildren(TarjetaActuadorPlanta)), 1)
        self.assertEqual(self._textos("bomba_agua")["posicion"], "80 %")
        self.assertEqual(self._textos("bomba_agua")["movimiento"], ("Inmóvil", "neutro"))

    def test_oculta_el_que_deja_de_llegar(self):
        self.vista.mostrar_actuadores([actuador("bomba_agua"), actuador("humidificador")])
        self.vista.mostrar_actuadores([actuador("bomba_agua")])
        self.assertFalse(self.vista.tarjetas["bomba_agua"].isHidden())
        self.assertTrue(self.vista.tarjetas["humidificador"].isHidden())

    def test_lista_vacia(self):
        self.vista.mostrar_actuadores([])
        self.assertFalse(self.vista.vacia.isHidden())
        self.assertEqual(self.vista.vacia.text(), MENSAJE_VACIA)
        self.assertEqual(self.vista.findChildren(TarjetaActuadorPlanta), [])


class PanelFalso:
    """Apunta lo que le pasa el controlador."""

    def __init__(self) -> None:
        self.lecturas = []
        self.actuadores = []

    def mostrar_lecturas(self, lecturas: list[dict], hora: str = "") -> None:
        self.lecturas.append(lecturas)

    def mostrar_actuadores(self, actuadores: list[dict]) -> None:
        self.actuadores.append(actuadores)


LECTURAS = [{"variable": "caudal", "valor": 11}]
ACTUADORES = [actuador("bomba_agua", consigna=80)]


@mock.patch.object(config, "SEGUNDOS_REFRESCO", 0.05)
class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.panel = PanelFalso()
        self.vista = PanelFalso()

    def _crear(self, vistas_actuadores=None) -> ControladorPanel:
        self.controlador = ControladorPanel(
            self.panel, lambda: (LECTURAS, ACTUADORES, []), vistas_actuadores)
        self.addCleanup(self.controlador.parar)
        return self.controlador

    def test_la_vista_recibe_los_actuadores_en_cada_refresco(self):
        self._crear([self.vista]).iniciar()
        esperar(0.3)
        self.assertGreaterEqual(len(self.vista.actuadores), 3)
        self.assertTrue(all(a == ACTUADORES for a in self.vista.actuadores))
        self.assertEqual(len(self.panel.actuadores), len(self.vista.actuadores))

    def test_sin_vistas_el_panel_sigue_igual(self):
        self._crear().iniciar()
        esperar(0.2)
        self.assertGreaterEqual(len(self.panel.lecturas), 1)
        self.assertGreaterEqual(len(self.panel.actuadores), 1)
        self.assertTrue(all(l == LECTURAS for l in self.panel.lecturas))
        self.assertTrue(all(a == ACTUADORES for a in self.panel.actuadores))

    def test_con_la_vista_de_verdad(self):
        vista = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, vista)
        self._crear([vista]).iniciar()
        esperar(0.2)
        self.assertEqual(list(vista.tarjetas), ["bomba_agua"])
        self.assertEqual(vista.tarjetas["bomba_agua"].consigna.text(), "Consigna 80 %")


if __name__ == "__main__":
    unittest.main()
