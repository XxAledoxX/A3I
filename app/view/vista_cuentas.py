"""Cuentas (Tech): todas las cuentas, pedir su desbloqueo (RF-084), su baja o su
reactivación (RF-083) o su cambio de nivel (RF-026) y hacerlo con el permiso aprobado."""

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
    QSpinBox,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from app.view.dialogo_contrasena import pedir_contrasena
from app.view.panel_planta import ETIQUETAS_SECTOR, poner_estado
from app.view.vista_solicitudes import _celda, campo_duracion, campo_motivo, selector_prioridad

COLUMNAS = ["Login", "Nombre", "Perfil", "Sector", "Nivel", "Cuenta", "Solicitud", ""]
COLUMNA_CUENTA = COLUMNAS.index("Cuenta")
COLUMNA_SOLICITUD = COLUMNAS.index("Solicitud")
COLUMNA_BOTONES = len(COLUMNAS) - 1

# Estado de la cuenta: texto y color
ETIQUETAS_CUENTA = {
    "activo": ("Activa", "ok"),
    "bloqueado": ("Bloqueada", "alarma"),
    "desactivado": ("Desactivada", "neutro"),
}

# Columna Solicitud: la última viva de este Tech para la cuenta
SOLICITUD_NINGUNA = "—"
SOLICITUD_ESPERANDO = "Esperando aprobación"
SOLICITUD_APROBADA = "Aprobada"
COLORES_SOLICITUD = {SOLICITUD_ESPERANDO: "aviso", SOLICITUD_APROBADA: "ok"}

# Acciones de los botones: texto y estilo
ACCIONES = {
    "pedir_desbloqueo": ("Pedir desbloqueo", "secundario"),
    "pedir_baja": ("Pedir baja", "secundario"),
    "pedir_reactivacion": ("Pedir reactivación", "secundario"),
    "desbloquear": ("Desbloquear", "primario"),
    "desactivar": ("Desactivar", "peligro"),
    "reactivar": ("Reactivar", "primario"),
    "pedir_cambio_nivel": ("Pedir cambio de nivel", "secundario"),
    "cambiar_nivel": ("Cambiar nivel", "primario"),
}
# Tipo de solicitud que crea cada «Pedir...»
TIPO_PEDIDO = {
    "pedir_desbloqueo": "desbloqueo_cuenta",
    "pedir_baja": "baja_usuario",
    "pedir_reactivacion": "reactivacion_cuenta",
    "pedir_cambio_nivel": "cambio_nivel",
}
# Acción que permite cada tipo una vez aprobado
ACCION_APROBADA = {
    "desbloqueo_cuenta": "desbloquear",
    "baja_usuario": "desactivar",
    "reactivacion_cuenta": "reactivar",
    "cambio_nivel": "cambiar_nivel",
}
# Lo que se puede pedir según el estado de la cuenta, sin solicitud viva
PEDIDOS_CUENTA = {
    "bloqueado": ["pedir_desbloqueo", "pedir_baja"],
    "activo": ["pedir_baja", "pedir_cambio_nivel"],
    "desactivado": ["pedir_reactivacion"],
}
PREGUNTAS = {
    "desbloquear": "¿Desbloquear la cuenta {login}?",
    "desactivar": "¿Desactivar la cuenta {login}?",
    "reactivar": "¿Reactivar la cuenta {login}?",
    "cambiar_nivel": "¿Cambiar el nivel de {login} a {nivel}?",
}
MENSAJES_HECHO = {
    "desbloquear": "Cuenta desbloqueada.",
    "desactivar": "Cuenta desactivada.",
    "reactivar": "Cuenta reactivada.",
    "cambiar_nivel": "Nivel cambiado.",
}

MENSAJE_VACIA = "No hay cuentas."
MENSAJE_PEDIDO = "Solicitud enviada. Falta que la apruebe el jefe o subjefe de perfil de la cuenta."
MENSAJE_MOTIVO = "El motivo es obligatorio"
PREGUNTA_CONTRASENA = "Escribe tu contraseña para confirmar."


def estado_fila(estado_cuenta: str, tipo: str | None, estado: str | None,
                fase: str | None) -> tuple[str, list[str]]:
    """Texto de la columna Solicitud y acciones de los botones, según el estado de la
    cuenta y la última solicitud del usuario para ella."""
    if estado == "pendiente":
        return SOLICITUD_ESPERANDO, []
    if estado == "aceptada" and fase in ("autorizada", "ejecucion"):
        accion = ACCION_APROBADA.get(tipo)
        return SOLICITUD_APROBADA, [accion] if accion else []
    # Sin solicitud viva: rechazada, cancelada, caducada o aceptada y ya cerrada
    return SOLICITUD_NINGUNA, list(PEDIDOS_CUENTA.get(estado_cuenta, []))


class DialogoPeticion(QDialog):
    """Motivo, prioridad y duración, con los mismos controles que «Nueva solicitud».
    El título es el de la acción («Pedir desbloqueo», «Pedir baja»...). Con nivel,
    añade un selector de 1 a 4 que empieza en él (cambio de nivel)."""

    def __init__(self, padre: QWidget | None, titulo: str, login: str,
                 nivel: int | None = None) -> None:
        super().__init__(padre)
        self.setWindowTitle(titulo)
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
        campos = [("Motivo", self.motivo), ("Prioridad", self.selector_prioridad),
                  ("Duración en minutos", self.duracion)]
        self.nivel = None
        if nivel is not None:
            self.nivel = QSpinBox()
            self.nivel.setRange(1, 4)
            self.nivel.setValue(nivel)
            campos.insert(0, ("Nivel nuevo", self.nivel))
        rejilla = QGridLayout()
        for i, (texto, widget) in enumerate(campos):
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

    def datos(self) -> tuple[str, str, int, int]:
        """(prioridad, motivo, duración, nivel); nivel 0 si el diálogo no lo pide."""
        nivel = self.nivel.value() if self.nivel is not None else 0
        return (self.selector_prioridad.currentData(), self.motivo.text(),
                self.duracion.value(), nivel)


class VistaCuentas(QWidget):
    """Emite abierta, actualizar_pedido,
    peticion_pedida(tipo, login, prioridad, motivo, duración, nivel) y
    ejecucion_pedida(acción, login, id_solicitud, fase, contraseña).
    nivel es el pedido en un cambio de nivel, y 0 en los demás tipos.
    El controlador le pasa los datos con mostrar_*."""

    abierta = Signal()
    actualizar_pedido = Signal()
    peticion_pedida = Signal(str, str, str, str, int, int)
    ejecucion_pedida = Signal(str, str, int, str, str)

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
        seccion = QLabel("Cuentas")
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

    def mostrar_cuentas(self, filas: list[dict], login_propio: str | None = None) -> None:
        """Pinta lo que devuelve cuentas. La cuenta del usuario sale sin botones."""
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
                str(fila["nivel"]),
            ]
            for j, texto in enumerate(textos):
                self.tabla.setItem(i, j, _celda(texto))

            texto_cuenta, color = ETIQUETAS_CUENTA.get(
                fila["estado_cuenta"], (fila["estado_cuenta"], "neutro"))
            self.tabla.setCellWidget(i, COLUMNA_CUENTA,
                                     self._centrado(self._estado(color, texto_cuenta)))

            solicitud, acciones = estado_fila(fila["estado_cuenta"], fila["tipo"],
                                              fila["estado"], fila["fase"])
            self.tabla.setCellWidget(i, COLUMNA_SOLICITUD, self._centrado(
                self._estado(COLORES_SOLICITUD.get(solicitud, "neutro"), solicitud)))

            if fila["login"] == login_propio or not acciones:
                self.tabla.removeCellWidget(i, COLUMNA_BOTONES)
            else:
                self.tabla.setCellWidget(i, COLUMNA_BOTONES, self._botones(fila, acciones))
        self.tabla.resizeRowsToContents()

    @staticmethod
    def _estado(color: str, texto: str) -> QLabel:
        etiqueta = QLabel()
        etiqueta.setTextFormat(Qt.PlainText)
        poner_estado(etiqueta, color, texto)
        return etiqueta

    def _botones(self, fila: dict, acciones: list[str]) -> QWidget:
        caja = QWidget()
        botones = QHBoxLayout(caja)
        botones.setContentsMargins(4, 2, 4, 2)
        for accion in acciones:
            texto, estilo = ACCIONES[accion]
            boton = QPushButton(texto)
            boton.setProperty("tipo", estilo)
            if accion in TIPO_PEDIDO:
                boton.clicked.connect(partial(self.pedir_peticion, accion, fila["login"],
                                              fila["nivel"]))
            else:
                boton.clicked.connect(partial(self.pedir_ejecucion, accion, fila["login"],
                                              fila["id_solicitud"], fila["fase"],
                                              fila["nivel_pedido"]))
            botones.addWidget(boton)
        botones.addStretch()
        return caja

    def _centrado(self, widget: QWidget) -> QWidget:
        caja = QWidget()
        fila = QHBoxLayout(caja)
        fila.setContentsMargins(4, 2, 4, 2)
        fila.addWidget(widget)
        fila.addStretch()
        return caja

    def pedir_peticion(self, accion: str, login: str, nivel: int, *_) -> None:
        """nivel es el actual de la cuenta: con él empieza el selector del cambio de
        nivel. Si se cancela el diálogo, no hace nada."""
        tipo = TIPO_PEDIDO[accion]
        datos = self.pedir_datos(ACCIONES[accion][0], login,
                                 nivel if tipo == "cambio_nivel" else None)
        if datos is not None:
            self.peticion_pedida.emit(tipo, login, *datos)

    def pedir_ejecucion(self, accion: str, login: str, id_solicitud: int, fase: str,
                        nivel_pedido: int | None, *_) -> None:
        """Confirmación y después la contraseña (RF-059); si se cancela, no hace nada."""
        pregunta = PREGUNTAS[accion].format(login=login, nivel=nivel_pedido)
        if not self.confirmar(pregunta, ACCIONES[accion][0]):
            return
        contrasena = self.pedir_contrasena_accion(ACCIONES[accion][0])
        if contrasena is not None:
            self.ejecucion_pedida.emit(accion, login, id_solicitud, fase, contrasena)

    def pedir_datos(self, titulo: str, login: str,
                    nivel: int | None = None) -> tuple[str, str, int, int] | None:
        """(prioridad, motivo, duración, nivel), o None si se cancela."""
        dialogo = DialogoPeticion(self, titulo, login, nivel)
        try:
            return dialogo.datos() if dialogo.exec() == QDialog.Accepted else None
        finally:
            dialogo.deleteLater()

    def confirmar(self, pregunta: str, titulo: str) -> bool:
        # A mano y no con QMessageBox.question para poner el texto plano (lleva el login)
        caja = QMessageBox(QMessageBox.Question, titulo, pregunta,
                           QMessageBox.Yes | QMessageBox.No, self)
        caja.setTextFormat(Qt.PlainText)
        try:
            return caja.exec() == QMessageBox.Yes
        finally:
            caja.deleteLater()

    def pedir_contrasena_accion(self, titulo: str) -> str | None:
        """La contraseña, o None si se cancela."""
        datos = pedir_contrasena(self, titulo, PREGUNTA_CONTRASENA)
        return datos[1] if datos is not None else None

    def peticion_enviada(self) -> None:
        self._poner_mensaje("nota", MENSAJE_PEDIDO)

    def accion_hecha(self, accion: str) -> None:
        self._poner_mensaje("nota", MENSAJES_HECHO[accion])

    def mostrar_error(self, texto: str) -> None:
        self._poner_mensaje("error", texto)

    def _poner_mensaje(self, tipo: str, texto: str) -> None:
        self.mensaje.setProperty("tipo", tipo)
        self.mensaje.setText(texto)
        self.mensaje.style().unpolish(self.mensaje)
        self.mensaje.style().polish(self.mensaje)
