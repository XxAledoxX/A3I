"""Cuentas (Tech): las cuentas bloqueadas, pedir su desbloqueo y desbloquearlas (RF-084)."""

from functools import partial

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.view.dialogo_contrasena import pedir_contrasena
from app.view.panel_planta import ETIQUETAS_SECTOR, poner_estado
from app.view.vista_solicitudes import _celda, campo_duracion, campo_motivo, selector_prioridad

COLUMNAS = ["Login", "Nombre", "Perfil", "Sector", "Estado", ""]

ESTADO_BLOQUEADA = "Bloqueada"
ESTADO_ESPERANDO = "Esperando aprobación"
ESTADO_APROBADA = "Aprobada"
COLORES_ESTADO = {ESTADO_BLOQUEADA: "alarma", ESTADO_ESPERANDO: "aviso", ESTADO_APROBADA: "ok"}

TEXTO_PEDIR = "Pedir desbloqueo"
TEXTO_DESBLOQUEAR = "Desbloquear"

MENSAJE_VACIA = "No hay cuentas bloqueadas."
MENSAJE_PEDIDO = "Desbloqueo pedido. Falta que lo apruebe el jefe o subjefe de perfil."
MENSAJE_DESBLOQUEADA = "Cuenta desbloqueada."
MENSAJE_MOTIVO = "El motivo es obligatorio"
PREGUNTA_CONTRASENA = "Escribe tu contraseña para confirmar el desbloqueo."


def estado_fila(estado: str | None, fase: str | None) -> tuple[str, str | None]:
    """Texto de la columna Estado y acción del botón ("pedir", "desbloquear" o None),
    según la última solicitud de desbloqueo del usuario para esa cuenta."""
    if estado == "pendiente":
        return ESTADO_ESPERANDO, None
    if estado == "aceptada" and fase in ("autorizada", "ejecucion"):
        return ESTADO_APROBADA, "desbloquear"
    # Sin solicitud, rechazada, cancelada, caducada o aceptada y ya cerrada
    return ESTADO_BLOQUEADA, "pedir"


class DialogoDesbloqueo(QDialog):
    """Motivo, prioridad y duración, con los mismos controles que «Nueva solicitud»."""

    def __init__(self, padre: QWidget | None, login: str) -> None:
        super().__init__(padre)
        self.setWindowTitle(TEXTO_PEDIR)
        self.setModal(True)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)

        # El login viene de la BD: que Qt no lo lea como HTML
        cuenta = QLabel(f"Cuenta: {login}")
        cuenta.setTextFormat(Qt.PlainText)
        layout.addWidget(cuenta)

        self.selector_prioridad = selector_prioridad()
        self.duracion = campo_duracion()
        self.motivo = campo_motivo()
        rejilla = QGridLayout()
        for i, (texto, widget) in enumerate([("Motivo", self.motivo),
                                             ("Prioridad", self.selector_prioridad),
                                             ("Duración en minutos", self.duracion)]):
            nombre = QLabel(texto)
            nombre.setProperty("tipo", "etiqueta")
            rejilla.addWidget(nombre, i, 0)
            rejilla.addWidget(widget, i, 1)
        layout.addLayout(rejilla)

        self.error = QLabel(MENSAJE_MOTIVO)
        self.error.setProperty("tipo", "error")
        self.error.hide()
        layout.addWidget(self.error)

        self.aceptar = QPushButton("Enviar")
        self.aceptar.setProperty("tipo", "primario")
        self.aceptar.setDefault(True)
        self.aceptar.clicked.connect(self._aceptar)
        self.cancelar = QPushButton("Cancelar")
        self.cancelar.clicked.connect(self.reject)
        botones = QHBoxLayout()
        botones.addStretch()
        botones.addWidget(self.cancelar)
        botones.addWidget(self.aceptar)
        layout.addSpacing(6)
        layout.addLayout(botones)

    def _aceptar(self) -> None:
        # Sin motivo no se envía: la BD también lo rechazaría
        if not self.motivo.text().strip():
            self.error.show()
            return
        self.accept()

    def datos(self) -> tuple[str, str, int]:
        """(prioridad, motivo, duración)."""
        return self.selector_prioridad.currentData(), self.motivo.text(), self.duracion.value()


class VistaCuentas(QWidget):
    """Emite abierta, actualizar_pedido, peticion_pedida(login, prioridad, motivo, duración)
    y desbloqueo_pedido(login, id_solicitud, fase, contraseña). El controlador le pasa
    los datos con mostrar_*."""

    abierta = Signal()
    actualizar_pedido = Signal()
    peticion_pedida = Signal(str, str, str, int)
    desbloqueo_pedido = Signal(str, int, str, str)

    def __init__(self, titulo: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)

        etiqueta = QLabel(titulo)
        etiqueta.setProperty("tipo", "titulo")
        layout.addWidget(etiqueta)

        # Los errores son los mensajes de la BD: en texto plano
        self.mensaje = QLabel()
        self.mensaje.setProperty("tipo", "nota")
        self.mensaje.setTextFormat(Qt.PlainText)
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
        seccion = QLabel("Cuentas bloqueadas")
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

    def mostrar_cuentas(self, filas: list[dict]) -> None:
        """Pinta lo que devuelve cuentas_bloqueadas."""
        # Aquí y no arriba: ventana_principal importa este módulo
        from app.view.ventana_principal import ETIQUETAS_PERFIL

        self.vacia.setVisible(not filas)
        self.tabla.setRowCount(len(filas))
        for i, fila in enumerate(filas):
            textos = [
                fila["login"],
                fila["nombre"],
                ETIQUETAS_PERFIL.get(fila["perfil"], fila["perfil"]),
                ETIQUETAS_SECTOR.get(fila["sector"], fila["sector"]),
            ]
            for j, texto in enumerate(textos):
                self.tabla.setItem(i, j, _celda(texto))

            texto, accion = estado_fila(fila["estado"], fila["fase"])
            estado = QLabel()
            estado.setTextFormat(Qt.PlainText)
            poner_estado(estado, COLORES_ESTADO[texto], texto)
            self.tabla.setCellWidget(i, 4, self._centrado(estado))

            boton = self._boton(fila, accion)
            if boton is None:
                self.tabla.removeCellWidget(i, 5)
            else:
                self.tabla.setCellWidget(i, 5, self._centrado(boton))
        self.tabla.resizeRowsToContents()

    def _boton(self, fila: dict, accion: str | None) -> QPushButton | None:
        login = fila["login"]
        if accion == "pedir":
            boton = QPushButton(TEXTO_PEDIR)
            boton.setProperty("tipo", "secundario")
            boton.clicked.connect(partial(self.pedir_peticion, login))
            return boton
        if accion == "desbloquear":
            boton = QPushButton(TEXTO_DESBLOQUEAR)
            boton.setProperty("tipo", "primario")
            boton.clicked.connect(
                partial(self.pedir_desbloqueo, login, fila["id_solicitud"], fila["fase"]))
            return boton
        return None

    def _centrado(self, widget: QWidget) -> QWidget:
        caja = QWidget()
        fila = QHBoxLayout(caja)
        fila.setContentsMargins(4, 2, 4, 2)
        fila.addWidget(widget)
        fila.addStretch()
        return caja

    def pedir_peticion(self, login: str, *_) -> None:
        """Si se cancela el diálogo, no hace nada."""
        datos = self.pedir_datos(login)
        if datos is not None:
            self.peticion_pedida.emit(login, *datos)

    def pedir_desbloqueo(self, login: str, id_solicitud: int, fase: str, *_) -> None:
        """Confirmación y después la contraseña (RF-059); si se cancela, no hace nada."""
        if not self.confirmar(f"¿Desbloquear la cuenta {login}?"):
            return
        contrasena = self.pedir_contrasena_desbloqueo()
        if contrasena is not None:
            self.desbloqueo_pedido.emit(login, id_solicitud, fase, contrasena)

    def pedir_datos(self, login: str) -> tuple[str, str, int] | None:
        """(prioridad, motivo, duración), o None si se cancela."""
        dialogo = DialogoDesbloqueo(self, login)
        try:
            return dialogo.datos() if dialogo.exec() == QDialog.Accepted else None
        finally:
            dialogo.deleteLater()

    def confirmar(self, pregunta: str) -> bool:
        # A mano y no con QMessageBox.question para poner el texto plano (lleva el login)
        caja = QMessageBox(QMessageBox.Question, TEXTO_DESBLOQUEAR, pregunta,
                           QMessageBox.Yes | QMessageBox.No, self)
        caja.setTextFormat(Qt.PlainText)
        try:
            return caja.exec() == QMessageBox.Yes
        finally:
            caja.deleteLater()

    def pedir_contrasena_desbloqueo(self) -> str | None:
        """La contraseña, o None si se cancela."""
        datos = pedir_contrasena(self, TEXTO_DESBLOQUEAR, PREGUNTA_CONTRASENA)
        return datos[1] if datos is not None else None

    def peticion_enviada(self) -> None:
        self._poner_mensaje("nota", MENSAJE_PEDIDO)

    def cuenta_desbloqueada(self) -> None:
        self._poner_mensaje("nota", MENSAJE_DESBLOQUEADA)

    def mostrar_error(self, texto: str) -> None:
        self._poner_mensaje("error", texto)

    def _poner_mensaje(self, tipo: str, texto: str) -> None:
        self.mensaje.setProperty("tipo", tipo)
        self.mensaje.setText(texto)
        self.mensaje.style().unpolish(self.mensaje)
        self.mensaje.style().polish(self.mensaje)
