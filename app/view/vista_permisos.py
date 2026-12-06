"""Mis permisos activos: los que se pueden empezar y los que están en marcha."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.view.panel_equipos import ETIQUETAS_DISPOSITIVO
from app.view.panel_planta import ETIQUETAS_SECTOR, poner_estado
from app.view.vista_solicitudes import (
    COLORES_FASE, ETIQUETA_AGOTADO, ETIQUETAS_FASE, ETIQUETAS_TIPO, _celda,
)

COLUMNAS = ["Tipo", "Sector", "Dispositivo", "Fase", "Inicio", "Fecha límite", ""]

MENSAJE_VACIA = "No tienes permisos activos."
MENSAJE_INICIADO = "Permiso iniciado."
MENSAJE_CERRADO = "Permiso cerrado."
MENSAJE_JUSTIFICACION = "La justificación es obligatoria"
PREGUNTA_INICIAR = "¿Iniciar el permiso? Solo se puede usar una vez."
PREGUNTA_CERRAR = "Qué se ha hecho con el permiso:"


def _fecha(valor) -> str:
    return valor.strftime("%d/%m/%Y %H:%M") if valor else "—"


class VistaPermisos(QWidget):
    """Emite abierta, actualizar_pedido, inicio_pedido(id) y cierre_pedido(id,
    justificación). El controlador le pasa los datos con mostrar_*."""

    abierta = Signal()
    actualizar_pedido = Signal()
    inicio_pedido = Signal(int)
    cierre_pedido = Signal(int, str)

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
        seccion = QLabel("Permisos")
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

    def mostrar_permisos(self, filas: list[dict]) -> None:
        """Pinta lo que devuelve mis_permisos_activos."""
        self.vacia.setVisible(not filas)
        self.tabla.setRowCount(len(filas))
        for i, fila in enumerate(filas):
            dispositivo = fila["dispositivo"]
            textos = [
                ETIQUETAS_TIPO.get(fila["tipo"], fila["tipo"]),
                ETIQUETAS_SECTOR.get(fila["sector"], fila["sector"]),
                ETIQUETAS_DISPOSITIVO.get(dispositivo, dispositivo) if dispositivo else "—",
            ]
            for j, texto in enumerate(textos):
                self.tabla.setItem(i, j, _celda(texto))

            fase = QLabel()
            if fila.get("tiempo_agotado"):
                poner_estado(fase, "aviso", ETIQUETA_AGOTADO)
            else:
                poner_estado(fase, COLORES_FASE.get(fila["fase"], "neutro"),
                             ETIQUETAS_FASE.get(fila["fase"], fila["fase"]))
            self.tabla.setCellWidget(i, 3, self._centrado(fase))
            self.tabla.setItem(i, 4, _celda(_fecha(fila["fecha_inicio"])))
            self.tabla.setItem(i, 5, _celda(_fecha(fila["fecha_limite"])))

            boton = self._boton(fila)
            if boton is None:
                self.tabla.removeCellWidget(i, 6)
            else:
                self.tabla.setCellWidget(i, 6, self._centrado(boton))
        self.tabla.resizeRowsToContents()

    def _boton(self, fila: dict) -> QPushButton | None:
        """Iniciar si está autorizado; Cerrar si está en ejecución."""
        id_solicitud = fila["id_solicitud"]
        if fila["fase"] == "autorizada":
            boton = QPushButton("Iniciar")
            boton.setProperty("tipo", "primario")
            boton.clicked.connect(lambda _=False: self.pedir_inicio(id_solicitud))
            return boton
        if fila["fase"] == "ejecucion":
            boton = QPushButton("Cerrar")
            boton.setProperty("tipo", "secundario")
            boton.clicked.connect(lambda _=False: self.pedir_cierre(id_solicitud))
            return boton
        return None

    def _centrado(self, widget: QWidget) -> QWidget:
        caja = QWidget()
        fila = QHBoxLayout(caja)
        fila.setContentsMargins(4, 2, 4, 2)
        fila.addWidget(widget)
        fila.addStretch()
        return caja

    def pedir_inicio(self, id_solicitud: int) -> None:
        if self.confirmar(PREGUNTA_INICIAR):
            self.inicio_pedido.emit(id_solicitud)

    def pedir_cierre(self, id_solicitud: int) -> None:
        """Sin justificación avisa sin llamar a la BD; si se cancela, no hace nada."""
        justificacion = self.pedir_justificacion()
        if justificacion is None:
            return
        if not justificacion.strip():
            self.mostrar_error(MENSAJE_JUSTIFICACION)
            return
        self.cierre_pedido.emit(id_solicitud, justificacion)

    def confirmar(self, pregunta: str) -> bool:
        respuesta = QMessageBox.question(self, "Iniciar permiso", pregunta)
        return respuesta == QMessageBox.Yes

    def pedir_justificacion(self) -> str | None:
        """Devuelve el texto escrito o None si se cancela."""
        texto, aceptado = QInputDialog.getMultiLineText(self, "Cerrar permiso",
                                                        PREGUNTA_CERRAR)
        return texto if aceptado else None

    def permiso_iniciado(self) -> None:
        self._poner_mensaje("nota", MENSAJE_INICIADO)

    def permiso_cerrado(self) -> None:
        self._poner_mensaje("nota", MENSAJE_CERRADO)

    def mostrar_error(self, texto: str) -> None:
        self._poner_mensaje("error", texto)

    def _poner_mensaje(self, tipo: str, texto: str) -> None:
        self.mensaje.setProperty("tipo", tipo)
        self.mensaje.setText(texto)
        self.mensaje.style().unpolish(self.mensaje)
        self.mensaje.style().polish(self.mensaje)
