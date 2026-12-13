"""Vídeo de la cámara del sector general (RF-064).

No hay cámara real hasta el segundo semestre: se dibuja una escena del acceso
con la barrera en su posición de la BD, o se pasan las fotos de
app/view/video/ si las hay. El giro, la inclinación y el zoom mueven el encuadre
sobre una imagen más grande que la vista.
"""

import random
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLabel

CARPETA_FOTOS = Path(__file__).resolve().parent / "video"
MS_FOTOGRAMA = 200
# Tamaño de la escena dibujada; la vista enseña un trozo
ANCHO_ESCENA, ALTO_ESCENA = 1600, 900
MENSAJE_SIN_SENAL = "Sin señal"


def cargar_fotos(carpeta: Path = CARPETA_FOTOS) -> list[QPixmap]:
    """Fotos de la carpeta en orden de nombre; si no hay, lista vacía."""
    if not carpeta.is_dir():
        return []
    rutas = sorted(p for p in carpeta.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    fotos = [QPixmap(str(ruta)) for ruta in rutas]
    return [foto for foto in fotos if not foto.isNull()]


def encuadre(ancho: float, alto: float, giro: int, inclinacion: int, zoom: int,
             proporcion: float) -> QRectF:
    """Trozo de la imagen que se ve: con zoom 1, la mitad del ancho.

    La inclinación solo recorre la mitad del alto que sobra, para que en los
    extremos no se vea solo cielo o solo suelo.
    """
    w = ancho * 0.5 / zoom
    h = min(alto, w / proporcion)
    x = (ancho - w) / 2 + giro / 90 * (ancho - w) / 2
    y = (alto - h) / 2 - inclinacion / 30 * (alto - h) / 4
    return QRectF(x, y, w, h)


def _valla(p: QPainter, desde: int, hasta: int) -> None:
    p.setPen(QPen(QColor("#52606d"), 4))
    for x in range(desde, hasta, 40):
        p.drawLine(x, 400, x, 520)
    p.drawLine(desde, 420, hasta, 420)
    p.drawLine(desde, 480, hasta, 480)


def _farola(p: QPainter, x: int) -> None:
    p.fillRect(x, 220, 10, 300, QColor("#323f4b"))
    p.fillRect(x - 30, 214, 70, 12, QColor("#323f4b"))
    p.setBrush(QColor("#fff3c4"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(x - 22, 232), 10, 6)


def _cono(p: QPainter, x: int, y: int) -> None:
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f35627"))
    p.drawPolygon([QPointF(x, y - 50), QPointF(x - 18, y), QPointF(x + 18, y)])
    p.setBrush(QColor("#f5f7fa"))
    p.drawRect(QRectF(x - 10, y - 30, 20, 8))


def dibujar_escena() -> QPixmap:
    """El acceso al sector general: pared con la puerta, garita, vallas y la barrera."""
    escena = QPixmap(ANCHO_ESCENA, ALTO_ESCENA)
    p = QPainter(escena)
    p.setRenderHint(QPainter.Antialiasing)
    p.fillRect(0, 0, ANCHO_ESCENA, 330, QColor("#c8d1da"))
    # Fondo detrás de las vallas
    p.fillRect(0, 330, ANCHO_ESCENA, 190, QColor("#7c8a6e"))
    p.fillRect(0, 520, ANCHO_ESCENA, ALTO_ESCENA - 520, QColor("#5f6b78"))
    # Edificio del sector con su puerta
    p.fillRect(480, 260, 680, 260, QColor("#b3bcc6"))
    p.fillRect(700, 340, 260, 180, QColor("#3d4752"))
    p.setPen(QColor("#1f2933"))
    p.setFont(QFont("Inter", 20, QFont.Bold))
    p.drawText(QRectF(700, 290, 260, 40), Qt.AlignCenter, "SECTORES 2 Y 3")
    _valla(p, 0, 480)
    _valla(p, 1160, ANCHO_ESCENA)
    # Garita del vigilante
    p.fillRect(220, 330, 250, 230, QColor("#e4e7eb"))
    p.fillRect(255, 370, 180, 80, QColor("#7b8794"))
    p.setFont(QFont("Inter", 14, QFont.Bold))
    p.drawText(QRectF(220, 470, 250, 30), Qt.AlignCenter, "CONTROL DE ACCESO")
    _farola(p, 130)
    _farola(p, 1450)
    # Suelo: línea de la calzada y conos
    p.setPen(QPen(QColor("#f5f7fa"), 6, Qt.DashLine))
    p.drawLine(0, 720, ANCHO_ESCENA, 720)
    p.setPen(QPen(QColor("#f5f7fa"), 6))
    p.drawLine(680, 600, 1080, 600)
    _cono(p, 620, 640)
    _cono(p, 1140, 640)
    # Poste de la barrera; el brazo se dibuja en cada fotograma
    p.fillRect(1040, 450, 40, 150, QColor("#323f4b"))
    p.end()
    return escena


class VideoCamara(QLabel):
    """Enseña «Sin señal» si la cámara no está operativa y el vídeo si lo está."""

    def __init__(self) -> None:
        super().__init__(MENSAJE_SIN_SENAL)
        self.setProperty("tipo", "video")
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(384, 216)
        self.fotos = cargar_fotos()
        self.escena = dibujar_escena() if not self.fotos else None
        self.fotograma = 0
        self.con_senal = False
        self.giro, self.inclinacion, self.zoom = 0, 0, 1
        self.posicion_barrera = 0
        self.temporizador = QTimer(self)
        self.temporizador.setInterval(MS_FOTOGRAMA)
        self.temporizador.timeout.connect(self._avanzar)

    def poner_senal(self, con_senal: bool) -> None:
        self.con_senal = con_senal
        self.setText("" if con_senal else MENSAJE_SIN_SENAL)
        self._ajustar_temporizador()
        self.update()

    def orientar(self, giro: int, inclinacion: int, zoom: int) -> None:
        self.giro, self.inclinacion, self.zoom = giro, inclinacion, zoom
        self.update()

    def poner_barrera(self, posicion: int) -> None:
        self.posicion_barrera = posicion
        self.update()

    # Solo se gasta CPU mientras el vídeo está en pantalla
    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        self._ajustar_temporizador()

    def hideEvent(self, evento) -> None:
        super().hideEvent(evento)
        self.temporizador.stop()

    def _ajustar_temporizador(self) -> None:
        if self.con_senal and self.isVisible():
            self.temporizador.start()
        else:
            self.temporizador.stop()

    def _avanzar(self) -> None:
        self.fotograma += 1
        self.update()

    def paintEvent(self, evento) -> None:
        if not self.con_senal:
            super().paintEvent(evento)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        destino = QRectF(self.rect())
        if self.fotos:
            imagen = self.fotos[self.fotograma % len(self.fotos)]
        else:
            imagen = self.escena
        origen = encuadre(imagen.width(), imagen.height(), self.giro, self.inclinacion,
                          self.zoom, destino.width() / destino.height())
        p.drawPixmap(destino, imagen, origen)
        if not self.fotos:
            self._dibujar_brazo(p, origen, destino)
        self._dibujar_ruido(p, destino)
        self._dibujar_rotulo(p, destino)
        p.end()

    def _dibujar_brazo(self, p: QPainter, origen: QRectF, destino: QRectF) -> None:
        """Brazo de la barrera: horizontal cerrada (0 %) y vertical abierta (100 %)."""
        escala = destino.width() / origen.width()
        p.save()
        p.translate(-origen.x() * escala, -origen.y() * escala)
        p.scale(escala, escala)
        p.translate(QPointF(1060, 470))
        p.rotate(-90 * self.posicion_barrera / 100)
        p.setPen(QPen(QColor("#1f2933"), 2))
        for i in range(6):
            p.setBrush(QColor("#e12d39") if i % 2 == 0 else QColor("#f5f7fa"))
            p.drawRect(QRectF(-60 - i * 60, -10, 60, 20))
        p.restore()

    def _dibujar_ruido(self, p: QPainter, destino: QRectF) -> None:
        aleatorio = random.Random(self.fotograma)
        p.setPen(QColor(255, 255, 255, 40))
        for _ in range(150):
            p.drawPoint(QPointF(aleatorio.uniform(0, destino.width()),
                                aleatorio.uniform(0, destino.height())))

    def _dibujar_rotulo(self, p: QPainter, destino: QRectF) -> None:
        p.fillRect(QRectF(0, 0, destino.width(), 34), QColor(16, 24, 39, 150))
        p.setFont(QFont("Cascadia Code", 10))
        p.setPen(QColor("#f5f7fa"))
        texto = f"CAM 01 · Sector 1 · {datetime.now():%d/%m/%Y %H:%M:%S}"
        p.drawText(destino.adjusted(10, 8, -10, -8), Qt.AlignLeft | Qt.AlignTop, texto)
        # Punto rojo que parpadea una vez por segundo
        if (self.fotograma * MS_FOTOGRAMA // 500) % 2 == 0:
            p.setBrush(QColor("#e12d39"))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(destino.width() - 22, 18), 6, 6)
