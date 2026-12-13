"""Alarmas de acceso de Seguridad, en «Puertas y accesos» (RF-071, HU-21)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.view.panel_planta import ETIQUETAS_SECTOR, poner_estado

ETIQUETAS_TIPO = {
    "acceso_denegado": "Intento de acceso denegado",
    "camara_caida": "Cámara sin conexión",
    "barrera_fallo": "Barrera en fallo",
}
# Prioridad: (estado de la etiqueta, texto)
PRIORIDADES = {"alta": ("alarma", "Prioridad alta"), "media": ("aviso", "Prioridad media")}
MENSAJE_SIN_ALARMAS = "No hay alarmas de acceso."
ETIQUETAS_DISPOSITIVO = {"camara": "Cámara", "barrera": "Barrera"}


def texto_alarma(alarma: dict) -> str:
    sector = ETIQUETAS_SECTOR.get(alarma["sector"], alarma["sector"])
    partes = [alarma["fecha"].strftime("%d/%m/%Y %H:%M:%S"), ETIQUETAS_DISPOSITIVO.get(alarma["dispositivo"], alarma["dispositivo"]),
              sector]
    if alarma["usuario"]:
        partes.append(f"por {alarma['usuario']}")
    return " · ".join(partes)


class TarjetaAlarma(QFrame):
    """Una alarma; emite atender_pedido con su id."""

    atender_pedido = Signal(int)

    def __init__(self, alarma: dict) -> None:
        super().__init__()
        self.setProperty("tipo", "tarjeta")
        self.id_alarma = alarma["id_alarma"]
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 12, 18, 12)

        textos = QVBoxLayout()
        self.titulo = QLabel(ETIQUETAS_TIPO.get(alarma["tipo"], alarma["tipo"]))
        self.titulo.setProperty("tipo", "etiqueta")
        self.datos = QLabel(texto_alarma(alarma))
        self.detalle = QLabel(alarma["detalle"] or "")
        self.detalle.setProperty("tipo", "nota")
        textos.addWidget(self.titulo)
        textos.addWidget(self.datos)
        textos.addWidget(self.detalle)
        layout.addLayout(textos, 1)

        self.estado = QLabel()
        if alarma["atendida_por"]:
            hora = alarma["fecha_atendida"].strftime("%H:%M")
            poner_estado(self.estado, "neutro", f"Atendida por {alarma['atendida_por']} a las {hora}")
        else:
            poner_estado(self.estado, *PRIORIDADES[alarma["prioridad"]])
        layout.addWidget(self.estado, 0, Qt.AlignVCenter)

        self.boton: QPushButton | None = None
        if not alarma["atendida_por"]:
            self.boton = QPushButton("Marcar como atendida")
            self.boton.setProperty("tipo", "secundario")
            self.boton.clicked.connect(lambda _=False: self.atender_pedido.emit(self.id_alarma))
            layout.addWidget(self.boton)


class VistaAlarmasAcceso(QWidget):
    """Recibe la lista con mostrar_alarmas(); emite atender_pedido(id_alarma)."""

    atender_pedido = Signal(int)

    def __init__(self, titulo: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(12)

        cabecera = QHBoxLayout()
        etiqueta = QLabel(titulo)
        etiqueta.setProperty("tipo", "titulo")
        self.actualizado = QLabel()
        self.actualizado.setProperty("tipo", "nota")
        cabecera.addWidget(etiqueta)
        cabecera.addStretch()
        cabecera.addWidget(self.actualizado)
        layout.addLayout(cabecera)
        subtitulo = QLabel("Alarmas de acceso. Las atendidas se ven durante 24 horas.")
        subtitulo.setProperty("tipo", "subtitulo")
        layout.addWidget(subtitulo)

        self.mensaje = QLabel()
        self.mensaje.setProperty("tipo", "error")
        self.mensaje.hide()
        layout.addWidget(self.mensaje)

        self.vacia = QLabel(MENSAJE_SIN_ALARMAS)
        self.vacia.setProperty("tipo", "nota")
        layout.addWidget(self.vacia)

        contenido = QWidget()
        self.lista = QVBoxLayout(contenido)
        self.lista.setContentsMargins(0, 0, 0, 0)
        self.lista.setSpacing(10)
        self.lista.addStretch()
        desplazable = QScrollArea()
        desplazable.setProperty("tipo", "panel")
        desplazable.setWidgetResizable(True)
        desplazable.setWidget(contenido)
        layout.addWidget(desplazable, 1)
        self.tarjetas: list[TarjetaAlarma] = []
        # Para no rehacer la lista cada 5 s si no ha cambiado
        self.ultimas: list[dict] | None = None

    def mostrar_alarmas(self, alarmas: list[dict], hora: str = "") -> None:
        if hora:
            self.actualizado.setText(f"Última actualización {hora}")
        if alarmas == self.ultimas:
            return
        self.ultimas = alarmas
        for tarjeta in self.tarjetas:
            tarjeta.deleteLater()
        self.tarjetas = []
        for alarma in alarmas:
            tarjeta = TarjetaAlarma(alarma)
            tarjeta.atender_pedido.connect(self.atender_pedido)
            self.lista.insertWidget(self.lista.count() - 1, tarjeta)
            self.tarjetas.append(tarjeta)
        self.vacia.setVisible(not alarmas)

    def pendientes(self) -> int:
        return sum(1 for t in self.tarjetas if t.boton is not None)

    def mostrar_error(self, texto: str) -> None:
        self.mensaje.setText(texto)
        self.mensaje.show()

    def ocultar_error(self) -> None:
        self.mensaje.hide()
