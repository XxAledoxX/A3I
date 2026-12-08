"""Por aprobar: solicitudes pendientes que el usuario puede aprobar o rechazar."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.view.dialogo_contrasena import pedir_contrasena
from app.view.panel_equipos import ETIQUETAS_DISPOSITIVO
from app.view.panel_planta import ETIQUETAS_SECTOR
from app.view.vista_solicitudes import ETIQUETAS_TIPO, PRIORIDADES, _celda

ETIQUETAS_PRIORIDAD = dict(PRIORIDADES)

COLUMNAS = ["Fecha", "Prioridad", "Tipo", "Solicitante", "Sector", "Dispositivo",
            "Duración", "Motivo", ""]

MENSAJE_VACIA = "No tienes solicitudes por aprobar."
MENSAJE_APROBADA = "Solicitud aprobada."
MENSAJE_RECHAZADA = "Solicitud rechazada."
ETIQUETA_COMENTARIO = "Comentario (opcional):"


class VistaPorAprobar(QWidget):
    """Emite abierta, actualizar_pedido, aprobacion_pedida(id, comentario, contraseña) y
    rechazo_pedido(id, comentario). El controlador le pasa los datos con mostrar_*."""

    abierta = Signal()
    actualizar_pedido = Signal()
    aprobacion_pedida = Signal(int, str, str)
    rechazo_pedido = Signal(int, str)

    def __init__(self, titulo: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)

        etiqueta = QLabel(titulo)
        etiqueta.setProperty("tipo", "titulo")
        layout.addWidget(etiqueta)

        self.mensaje = QLabel()
        self.mensaje.setProperty("tipo", "nota")
        self.mensaje.setWordWrap(True)
        layout.addWidget(self.mensaje)

        layout.addWidget(self._lista(), 1)

    def _lista(self) -> QFrame:
        caja = QFrame()
        caja.setProperty("tipo", "tarjeta")
        columna = QVBoxLayout(caja)
        columna.setContentsMargins(18, 14, 18, 14)
        columna.setSpacing(10)

        cabecera = QHBoxLayout()
        seccion = QLabel("Pendientes")
        seccion.setProperty("tipo", "seccion")
        self.boton_actualizar = QPushButton("Actualizar")
        self.boton_actualizar.setProperty("tipo", "secundario")
        self.boton_actualizar.clicked.connect(self.actualizar_pedido.emit)
        cabecera.addWidget(seccion)
        cabecera.addStretch()
        cabecera.addWidget(self.boton_actualizar)
        columna.addLayout(cabecera)

        self.vacia = QLabel(MENSAJE_VACIA)
        self.vacia.setProperty("tipo", "nota")
        columna.addWidget(self.vacia)

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionMode(QAbstractItemView.NoSelection)
        self.tabla.verticalHeader().hide()
        # Una línea por fila y cada columna al ancho de su contenido; si no cabe, scroll
        self.tabla.setWordWrap(False)
        self.tabla.setTextElideMode(Qt.ElideNone)
        self.tabla.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        columna.addWidget(self.tabla, 1)
        return caja

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        self.abierta.emit()

    def mostrar_solicitudes(self, filas: list[dict]) -> None:
        """Pinta lo que devuelve por_aprobar."""
        self.vacia.setVisible(not filas)
        self.tabla.setRowCount(len(filas))
        for i, fila in enumerate(filas):
            dispositivo = fila["dispositivo"]
            textos = [
                fila["fecha_creacion"].strftime("%d/%m/%Y %H:%M"),
                ETIQUETAS_PRIORIDAD.get(fila["prioridad"], fila["prioridad"]),
                ETIQUETAS_TIPO.get(fila["tipo"], fila["tipo"]),
                fila["solicitante"],
                ETIQUETAS_SECTOR.get(fila["sector"], fila["sector"]),
                ETIQUETAS_DISPOSITIVO.get(dispositivo, dispositivo) if dispositivo else "—",
                f"{fila['duracion_min']} min",
                fila["motivo"],
            ]
            for j, texto in enumerate(textos):
                self.tabla.setItem(i, j, _celda(texto))
            self.tabla.setCellWidget(i, len(textos), self._botones(fila))
        self.tabla.resizeRowsToContents()

    def _botones(self, fila: dict) -> QWidget:
        id_solicitud, solicitante = fila["id_solicitud"], fila["solicitante"]
        aprobar = QPushButton("Aprobar")
        aprobar.setProperty("tipo", "primario")
        aprobar.clicked.connect(
            lambda _=False: self.pedir_decision(id_solicitud, solicitante, True))
        rechazar = QPushButton("Rechazar")
        rechazar.setProperty("tipo", "peligro")
        rechazar.clicked.connect(
            lambda _=False: self.pedir_decision(id_solicitud, solicitante, False))

        caja = QWidget()
        botones = QHBoxLayout(caja)
        botones.setContentsMargins(4, 2, 4, 2)
        botones.addWidget(aprobar)
        botones.addWidget(rechazar)
        botones.addStretch()
        return caja

    def pedir_decision(self, id_solicitud: int, solicitante: str, aprobar: bool) -> None:
        """Pregunta con un comentario opcional; si se cancela, no hace nada.
        Aprobar pide además la contraseña (RF-059)."""
        verbo = "Aprobar" if aprobar else "Rechazar"
        titulo, pregunta = f"{verbo} solicitud", f"¿{verbo} la solicitud de {solicitante}?"
        if aprobar:
            datos = self.pedir_aprobacion(titulo, pregunta)
            if datos is not None:
                self.aprobacion_pedida.emit(id_solicitud, *datos)
            return
        comentario = self.pedir_comentario(titulo, pregunta)
        if comentario is not None:
            self.rechazo_pedido.emit(id_solicitud, comentario)

    def pedir_aprobacion(self, titulo: str, pregunta: str) -> tuple[str, str] | None:
        """(comentario, contraseña), o None si se cancela."""
        return pedir_contrasena(self, titulo, pregunta, ETIQUETA_COMENTARIO)

    def pedir_comentario(self, titulo: str, pregunta: str) -> str | None:
        """Devuelve el comentario (puede ser vacío) o None si se cancela."""
        texto, aceptado = QInputDialog.getText(
            self, titulo, f"{pregunta}\n\n{ETIQUETA_COMENTARIO}")
        return texto if aceptado else None

    def decision_hecha(self, aprobada: bool) -> None:
        self._poner_mensaje("nota", MENSAJE_APROBADA if aprobada else MENSAJE_RECHAZADA)

    def mostrar_error(self, texto: str) -> None:
        self._poner_mensaje("error", texto)

    def _poner_mensaje(self, tipo: str, texto: str) -> None:
        self.mensaje.setProperty("tipo", tipo)
        self.mensaje.setText(texto)
        self.mensaje.style().unpolish(self.mensaje)
        self.mensaje.style().polish(self.mensaje)
