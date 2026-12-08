"""Indicador de un actuador: arco de 0 a 100 con la posición y la consigna, y
una rueda debajo para elegir la consigna."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen, QPolygonF
from PySide6.QtWidgets import QDial, QHBoxLayout, QVBoxLayout, QWidget

from app.view.estilos import PALETA

RADIO = 90
GROSOR = 16
# Las flechas se quedan a esta distancia del trazo
SEPARACION = 3
LARGO_FLECHA = 12
ANCHO_FLECHA = 12
ALTO_MARCAS = 18
MARGEN = SEPARACION + LARGO_FLECHA + 4
LADO_RUEDA = 110
MARCA_CORTA = 4
MARCA_LARGA = 9
# Recorrido de QDial sin dar la vuelta: el 0 a 240° y el 100 a -60°
ANGULO_RUEDA_MIN = 240
ANGULO_RUEDA_MAX = -60
# Lo que tarda el dibujo en llegar a un dato real distinto del dibujado (RF-056)
DURACION_DESLIZ = 0.6

COLOR_FONDO = PALETA["borde"]
COLOR_RECORRIDO = PALETA["verde_texto"]
COLOR_ZONAS = {"restringida": PALETA["ambar_medio"], "prohibida": PALETA["rojo_medio"]}
# El tramo pendiente va entero del color de la banda de la consigna
COLORES_PENDIENTE = {"normal": PALETA["verde"], "restringida": PALETA["ambar"],
                     "prohibida": PALETA["rojo"]}
COLOR_POSICION = PALETA["azul_marino"]
COLOR_CONSIGNA = PALETA["turquesa"]
COLOR_MARCAS = PALETA["pizarra"]
COLOR_RUEDA = PALETA["fondo"]
COLOR_BORDE_RUEDA = PALETA["borde"]


def limitar(valor: float) -> float:
    return max(0, min(100, valor))


def tramos(posicion: float, consigna: float) -> tuple[float, float, float]:
    """Recorrido de 0 al menor de los dos y pendiente del menor al mayor, suba o baje."""
    desde, hasta = sorted((limitar(posicion), limitar(consigna)))
    return desde, desde, hasta


def banda(valor: int, max_normal: int | None, max_restringida: int | None) -> str:
    """Bandas solo por arriba; sin bandas todo es normal."""
    if max_normal is None or max_restringida is None:
        return "normal"
    if valor > max_restringida:
        return "prohibida"
    if valor > max_normal:
        return "restringida"
    return "normal"


def angulo(valor: float) -> float:
    """Grados como los cuenta Qt: 0 a la izquierda (180°) y 100 a la derecha (0°)."""
    return 180 - 1.8 * limitar(valor)


def posicion_prevista(real: float, consigna: float, velocidad: float, en_movimiento: bool,
                      segundos: float, paso_s: float) -> float:
    """Dónde estará entre dos datos reales: hacia la consigna a su velocidad, sin pasarla
    y como mucho un paso del simulador por delante del dato real."""
    if not en_movimiento or velocidad <= 0:
        return real
    avance = velocidad * min(max(segundos, 0.0), paso_s)
    if consigna >= real:
        return min(real + avance, consigna)
    return max(real - avance, consigna)


def deslizar(desde: float, hasta: float, segundos: float,
             duracion: float = DURACION_DESLIZ) -> float:
    """De desde a hasta en duracion segundos; pasado ese tiempo, hasta."""
    if segundos >= duracion:
        return hasta
    return desde + (hasta - desde) * max(segundos, 0.0) / duracion


def punto(centro: QPointF, radio: float, grados: float) -> QPointF:
    radianes = math.radians(grados)
    return QPointF(centro.x() + radio * math.cos(radianes),
                   centro.y() - radio * math.sin(radianes))


def angulo_rueda(valor: int) -> float:
    return ANGULO_RUEDA_MIN + (ANGULO_RUEDA_MAX - ANGULO_RUEDA_MIN) * limitar(valor) / 100


class RuedaConsigna(QDial):
    """QDial plano: solo cambia cómo se pinta; ratón, teclado y señales son los suyos."""

    def paintEvent(self, evento: QPaintEvent) -> None:
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.Antialiasing)
        centro = QPointF(self.width() / 2, self.height() / 2)
        fuera = min(self.width(), self.height()) / 2 - 1
        radio = fuera - MARCA_LARGA - 3

        pintor.setPen(QPen(QColor(COLOR_MARCAS), 1.5))
        for valor in range(0, 101, 5):
            largo = MARCA_LARGA if valor % 25 == 0 else MARCA_CORTA
            grados = angulo_rueda(valor)
            pintor.drawLine(punto(centro, fuera - largo, grados), punto(centro, fuera, grados))

        pintor.setPen(QPen(QColor(COLOR_BORDE_RUEDA), 1.5))
        pintor.setBrush(QColor(COLOR_RUEDA))
        pintor.drawEllipse(centro, radio, radio)

        pintor.setPen(QPen(QColor(COLOR_CONSIGNA), 3, Qt.SolidLine, Qt.RoundCap))
        pintor.drawLine(centro, punto(centro, radio * 0.75, angulo_rueda(self.value())))
        pintor.setPen(Qt.NoPen)
        pintor.setBrush(QColor(COLOR_CONSIGNA))
        pintor.drawEllipse(centro, 5, 5)
        pintor.end()


class IndicadorActuador(QWidget):
    consigna_elegida = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.posicion = 0
        self.consigna = 0
        self.max_normal: int | None = None
        self.max_restringida: int | None = None

        self.rueda = RuedaConsigna()
        self.rueda.setRange(0, 100)
        self.rueda.setSingleStep(1)
        self.rueda.setWrapping(False)
        self.rueda.setFixedSize(LADO_RUEDA, LADO_RUEDA)
        self.rueda.valueChanged.connect(self._al_girar)

        fila = QHBoxLayout()
        fila.addStretch()
        fila.addWidget(self.rueda)
        fila.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # El arco se pinta en este hueco
        layout.addSpacing(MARGEN + RADIO + GROSOR // 2 + ALTO_MARCAS)
        layout.addLayout(fila)
        self.setMinimumWidth(2 * (RADIO + GROSOR + MARGEN))

    def poner_posicion(self, valor: float) -> None:
        """La posición dibujada; puede ir por delante del dato real (RF-056)."""
        self.posicion = limitar(valor)
        self.update()

    def poner_bandas(self, max_normal: int | None, max_restringida: int | None) -> None:
        self.max_normal = max_normal
        self.max_restringida = max_restringida
        self.update()

    def banda_consigna(self) -> str:
        return banda(self.consigna, self.max_normal, self.max_restringida)

    def poner_consigna(self, valor: int) -> None:
        """Desde fuera: mueve también la rueda, sin avisar de que se ha elegido."""
        self.consigna = limitar(valor)
        self.rueda.blockSignals(True)
        self.rueda.setValue(self.consigna)
        self.rueda.blockSignals(False)
        self.update()

    def _al_girar(self, valor: int) -> None:
        self.consigna = valor
        self.update()
        self.consigna_elegida.emit(valor)

    def paintEvent(self, evento: QPaintEvent) -> None:
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.Antialiasing)
        centro = QPointF(self.width() / 2, MARGEN + GROSOR / 2 + RADIO)
        caja = QRectF(centro.x() - RADIO, centro.y() - RADIO, 2 * RADIO, 2 * RADIO)

        recorrido, desde, hasta = tramos(self.posicion, self.consigna)
        trazos = [(0, 100, COLOR_FONDO)]
        if self.max_normal is not None and self.max_restringida is not None:
            trazos += [(self.max_normal, self.max_restringida, COLOR_ZONAS["restringida"]),
                       (self.max_restringida, 100, COLOR_ZONAS["prohibida"])]
        trazos += [(0, recorrido, COLOR_RECORRIDO),
                   (desde, hasta, COLORES_PENDIENTE[self.banda_consigna()])]
        for inicio, fin, color in trazos:
            if fin > inicio:
                pintor.setPen(QPen(QColor(color), GROSOR, Qt.SolidLine, Qt.FlatCap))
                # drawArc cuenta en dieciseisavos de grado y en sentido antihorario
                pintor.drawArc(caja, round(angulo(fin) * 16), round(1.8 * (fin - inicio) * 16))

        borde_fuera = RADIO + GROSOR / 2 + SEPARACION
        borde_dentro = RADIO - GROSOR / 2 - SEPARACION
        self._flecha(pintor, centro, self.posicion, borde_fuera,
                     borde_fuera + LARGO_FLECHA, COLOR_POSICION)
        self._flecha(pintor, centro, self.consigna, borde_dentro,
                     borde_dentro - LARGO_FLECHA, COLOR_CONSIGNA)

        pintor.setPen(QColor(COLOR_MARCAS))
        alto = centro.y() + GROSOR / 2
        for valor, x in ((0, centro.x() - RADIO), (100, centro.x() + RADIO)):
            pintor.drawText(QRectF(x - 20, alto, 40, ALTO_MARCAS), Qt.AlignCenter, str(valor))
        pintor.end()

    def _flecha(self, pintor: QPainter, centro: QPointF, valor: float,
                radio_punta: float, radio_base: float, color: str) -> None:
        """Triángulo con la punta en radio_punta y la base en radio_base."""
        grados = angulo(valor)
        # Medio ancho de la base, pasado a grados sobre ese radio
        abertura = math.degrees((ANCHO_FLECHA / 2) / radio_base)
        triangulo = QPolygonF([punto(centro, radio_punta, grados),
                               punto(centro, radio_base, grados + abertura),
                               punto(centro, radio_base, grados - abertura)])
        pintor.setPen(Qt.NoPen)
        pintor.setBrush(QColor(color))
        pintor.drawPolygon(triangulo)


if __name__ == "__main__":
    # Demo: python -m app.view.indicador_actuador
    import sys

    from PySide6.QtWidgets import QApplication

    from app.view.estilos import aplicar_estilos

    app = QApplication(sys.argv)
    aplicar_estilos(app)
    indicador = IndicadorActuador()
    indicador.poner_posicion(20)
    indicador.poner_consigna(60)
    indicador.show()
    sys.exit(app.exec())
