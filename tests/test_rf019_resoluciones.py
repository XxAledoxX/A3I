"""RF-019: las ventanas se adaptan a distintas resoluciones. No usa BD.

    python -m unittest -v tests.test_rf019_resoluciones
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from app.view.estilos import aplicar_estilos
from app.view.pantalla import ajustar_a_pantalla
from app.view.ventana_login import VentanaLogin
from app.view.ventana_principal import VentanaPrincipal

app = QApplication.instance() or QApplication([])
aplicar_estilos(app)

# Los jefes de perfil tienen todas las secciones de su perfil
PERFILES = ("cientificos", "seguridad", "tech")
PEQUENA = (1024, 600)


class PruebasResoluciones(unittest.TestCase):

    def setUp(self):
        self.vivas = []

    def _ventana(self, perfil: str) -> VentanaPrincipal:
        ventana = VentanaPrincipal(perfil, "jefe_perfil")
        self.vivas.append(ventana)
        ventana.show()
        return ventana

    def test_caben_en_una_pantalla_pequena(self):
        ancho, alto = PEQUENA
        login = VentanaLogin()
        self.vivas.append(login)
        self.assertLessEqual(login.minimumSizeHint().width(), ancho)
        self.assertLessEqual(login.minimumSizeHint().height(), alto)
        for perfil in PERFILES:
            ventana = self._ventana(perfil)
            for indice in range(ventana.paginas.count()):
                ventana.paginas.setCurrentIndex(indice)
                with self.subTest(perfil=perfil, indice=indice):
                    minimo = ventana.minimumSizeHint()
                    self.assertLessEqual(minimo.width(), ancho)
                    self.assertLessEqual(minimo.height(), alto)

    def test_a_1280_ninguna_seccion_se_desplaza_a_lo_ancho(self):
        for perfil in PERFILES:
            ventana = self._ventana(perfil)
            ventana.resize(1280, 720)
            for indice in range(ventana.paginas.count()):
                ventana.paginas.setCurrentIndex(indice)
                app.processEvents()
                with self.subTest(perfil=perfil, indice=indice):
                    self.assertEqual(ventana.desplazable.horizontalScrollBar().maximum(), 0)

    def test_en_pequena_se_desplaza_en_vez_de_cortar(self):
        ventana = self._ventana("cientificos")
        ventana.resize(*PEQUENA)
        ventana.paginas.setCurrentWidget(ventana.historico)
        app.processEvents()
        self.assertEqual(ventana.size().toTuple(), PEQUENA)
        self.assertGreater(ventana.desplazable.verticalScrollBar().maximum(), 0)
        # A tamaño normal ya no hace falta
        ventana.resize(1920, 1080)
        app.processEvents()
        self.assertEqual(ventana.desplazable.verticalScrollBar().maximum(), 0)

    def test_la_pagina_sigue_siendo_la_seccion(self):
        ventana = self._ventana("seguridad")
        self.assertIs(ventana.paginas.currentWidget(), ventana.panel)
        self.assertIs(ventana.desplazable.widget(), ventana.paginas)

    def test_tamano_inicial_segun_la_pantalla(self):
        for pantalla, esperado in (((1920, 1080), (1366, 768)), ((1280, 720), (1280, 720)),
                                   ((1024, 600), (1024, 600))):
            with self.subTest(pantalla=pantalla):
                ventana = mock.Mock()
                ventana.screen.return_value.availableGeometry.return_value = QRect(0, 0, *pantalla)
                ajustar_a_pantalla(ventana, 1366, 768)
                ventana.resize.assert_called_once_with(*esperado)


if __name__ == "__main__":
    unittest.main()
