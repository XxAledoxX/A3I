"""Avisos a los jefes: cuentas bloqueadas (RF-006) y cambios en el detector de llama (RF-043)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

MENSAJE_SIN_AVISOS = "No hay avisos pendientes."


def texto_aviso(aviso: dict) -> str:
    fecha = aviso["fecha"].strftime("%d/%m/%Y %H:%M")
    quien = f"{aviso['nombre_afectado']} ({aviso['login_afectado']})"
    # Cambios de Tech en el detector de llama (RF-043): el afectado es quien lo cambió
    if aviso["tipo"] == "cambio_llama":
        return f"Detector de llama · {aviso.get('detalle') or ''} · {quien} · {fecha}"
    return f"Cuenta bloqueada: {quien} · {fecha}"


class DialogoAvisos(QDialog):
    """Un aviso por fila con su botón. Emite marcar_pedido con el id del aviso."""

    marcar_pedido = Signal(int)

    def __init__(self, padre: QWidget | None, avisos: list[dict]) -> None:
        super().__init__(padre)
        self.setWindowTitle("Avisos")
        self.setMinimumWidth(520)

        self.layout_avisos = QVBoxLayout(self)
        self.layout_avisos.setContentsMargins(20, 18, 20, 18)
        self.layout_avisos.setSpacing(8)

        explicacion = QLabel("Estas cuentas se han bloqueado por demasiados intentos fallidos. "
                             "Para desbloquear una, Tech pide el desbloqueo y lo aprueba "
                             "el jefe o subjefe de perfil de esa cuenta.")
        explicacion.setWordWrap(True)
        explicacion.setVisible(any(a["tipo"] == "bloqueo_cuenta" for a in avisos))
        self.layout_avisos.addWidget(explicacion)

        self.filas: dict[int, QFrame] = {}
        for aviso in avisos:
            self._fila(aviso)

        self.vacio = QLabel(MENSAJE_SIN_AVISOS)
        self.vacio.setVisible(not avisos)
        self.layout_avisos.addWidget(self.vacio)

        cerrar = QPushButton("Cerrar")
        cerrar.clicked.connect(self.accept)
        self.layout_avisos.addWidget(cerrar)

    def _fila(self, aviso: dict) -> None:
        fila = QFrame()
        layout = QHBoxLayout(fila)
        layout.setContentsMargins(0, 0, 0, 0)
        texto = QLabel(texto_aviso(aviso))
        # El motivo lo escribe otra persona: que Qt no lo lea como HTML
        texto.setTextFormat(Qt.PlainText)
        texto.setWordWrap(True)
        boton = QPushButton("Marcar como leído")
        boton.setProperty("tipo", "secundario")
        id_notificacion = aviso["id_notificacion"]
        boton.clicked.connect(lambda _=False: self._marcar(id_notificacion))
        layout.addWidget(texto, 1)
        layout.addWidget(boton)
        self.layout_avisos.addWidget(fila)
        self.filas[id_notificacion] = fila

    def _marcar(self, id_notificacion: int) -> None:
        self.filas.pop(id_notificacion).hide()
        self.vacio.setVisible(not self.filas)
        self.marcar_pedido.emit(id_notificacion)
