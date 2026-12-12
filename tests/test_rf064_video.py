"""RF-064: vídeo de la cámara con la escena dibujada o las fotos de la carpeta.

No usan BD.

    python -m unittest -v tests.test_rf064_video
"""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

from app.view.panel_seguridad import PanelSeguridad
from app.view.video_camara import (
    ALTO_ESCENA,
    ANCHO_ESCENA,
    MENSAJE_SIN_SENAL,
    VideoCamara,
    cargar_fotos,
    encuadre,
)

app = QApplication.instance() or QApplication([])


class PruebasEncuadre(unittest.TestCase):
    def test_centrado(self):
        trozo = encuadre(1600, 900, 0, 0, 1, 16 / 9)
        self.assertEqual((trozo.width(), trozo.height()), (800, 450))
        self.assertEqual(trozo.center().x(), 800)
        self.assertEqual(trozo.center().y(), 450)

    def test_giro_en_los_extremos(self):
        self.assertEqual(encuadre(1600, 900, -90, 0, 1, 16 / 9).left(), 0)
        self.assertEqual(encuadre(1600, 900, 90, 0, 1, 16 / 9).right(), 1600)

    def test_zoom_reduce_el_trozo(self):
        self.assertEqual(encuadre(1600, 900, 0, 0, 4, 16 / 9).width(), 200)

    def test_inclinar_hacia_arriba_sube(self):
        arriba = encuadre(1600, 900, 0, 30, 1, 16 / 9)
        abajo = encuadre(1600, 900, 0, -30, 1, 16 / 9)
        self.assertLess(arriba.top(), abajo.top())
        self.assertGreaterEqual(arriba.top(), 0)
        self.assertLessEqual(abajo.bottom(), 900)

    def test_nunca_se_sale(self):
        for giro in (-90, 0, 90):
            for inclinacion in (-30, 0, 30):
                for zoom in (1, 4):
                    trozo = encuadre(ANCHO_ESCENA, ALTO_ESCENA, giro, inclinacion, zoom, 16 / 9)
                    self.assertGreaterEqual(trozo.left(), 0)
                    self.assertGreaterEqual(trozo.top(), 0)
                    self.assertLessEqual(trozo.right(), ANCHO_ESCENA)
                    self.assertLessEqual(trozo.bottom(), ALTO_ESCENA)


class PruebasVideo(unittest.TestCase):
    def setUp(self):
        self.video = VideoCamara()
        self.video.resize(640, 360)
        self.video.show()

    def tearDown(self):
        self.video.hide()

    def test_sin_senal_al_empezar(self):
        self.assertEqual(self.video.text(), MENSAJE_SIN_SENAL)
        self.assertFalse(self.video.temporizador.isActive())

    def test_con_senal_avanza(self):
        self.video.poner_senal(True)
        self.assertEqual(self.video.text(), "")
        self.assertTrue(self.video.temporizador.isActive())
        antes = self.video.fotograma
        self.video._avanzar()
        self.assertEqual(self.video.fotograma, antes + 1)

    def test_oculto_no_gasta(self):
        self.video.poner_senal(True)
        self.video.hide()
        self.assertFalse(self.video.temporizador.isActive())

    def test_la_barrera_se_ve_en_el_video(self):
        # Centrado y con zoom, el brazo cerrado cruza el centro de la imagen
        self.video.poner_senal(True)
        self.video.orientar(10, 0, 2)
        cerrada = self.video.grab().toImage()
        self.video.poner_barrera(100)
        abierta = self.video.grab().toImage()
        self.assertNotEqual(cerrada, abierta)


class PruebasFotos(unittest.TestCase):
    def test_carpeta_que_no_existe(self):
        self.assertEqual(cargar_fotos(Path("/no/existe")), [])

    def test_solo_imagenes_en_orden(self):
        with tempfile.TemporaryDirectory() as carpeta:
            for nombre, color in (("b.png", "red"), ("a.png", "blue")):
                foto = QPixmap(32, 18)
                foto.fill(QColor(color))
                foto.save(str(Path(carpeta) / nombre))
            (Path(carpeta) / "LEEME.md").write_text("no es una foto")
            fotos = cargar_fotos(Path(carpeta))
        self.assertEqual(len(fotos), 2)
        self.assertEqual(fotos[0].toImage().pixelColor(0, 0), QColor("blue"))


class PruebasPanel(unittest.TestCase):
    def setUp(self):
        self.panel = PanelSeguridad("Cámaras")

    def _actuadores(self, estado_camara: str, posicion_barrera: int = 0) -> list[dict]:
        return [
            {"nombre": "barrera", "sector": "general", "posicion": posicion_barrera,
             "movimiento": "inmovil", "estado": "operativo", "consigna": posicion_barrera},
            {"nombre": "camara", "sector": "general", "posicion": 0,
             "movimiento": "inmovil", "estado": estado_camara, "consigna": 0},
        ]

    def test_senal_solo_si_esta_operativa(self):
        self.panel.mostrar_actuadores(self._actuadores("operativo"))
        self.assertTrue(self.panel.camara.video.con_senal)
        self.panel.mostrar_actuadores(self._actuadores("mantenimiento"))
        self.assertFalse(self.panel.camara.video.con_senal)
        self.assertEqual(self.panel.camara.video.text(), MENSAJE_SIN_SENAL)

    def test_pasa_la_barrera_y_la_orientacion(self):
        self.panel.mostrar_actuadores(self._actuadores("operativo", 100))
        self.assertEqual(self.panel.camara.video.posicion_barrera, 100)
        self.panel.camara.mostrar_camara({"giro": 30, "inclinacion": -10, "zoom": 3})
        video = self.panel.camara.video
        self.assertEqual((video.giro, video.inclinacion, video.zoom), (30, -10, 3))


if __name__ == "__main__":
    unittest.main()
