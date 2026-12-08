"""Cuadro de confirmación con la contraseña para las acciones críticas (RF-059)."""

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

MENSAJE_VACIA = "Escribe la contraseña"
ETIQUETA_CONTRASENA = "Contraseña:"


class DialogoContrasena(QDialog):
    """La pregunta de siempre, un comentario opcional y la contraseña."""

    def __init__(self, padre: QWidget | None, titulo: str, pregunta: str,
                 etiqueta_comentario: str | None = None) -> None:
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.setModal(True)
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)

        texto = QLabel(pregunta)
        texto.setWordWrap(True)
        layout.addWidget(texto)

        self.comentario: QLineEdit | None = None
        if etiqueta_comentario is not None:
            layout.addSpacing(6)
            layout.addWidget(self._etiqueta(etiqueta_comentario))
            self.comentario = QLineEdit()
            layout.addWidget(self.comentario)

        layout.addSpacing(6)
        layout.addWidget(self._etiqueta(ETIQUETA_CONTRASENA))
        self.contrasena = QLineEdit()
        self.contrasena.setEchoMode(QLineEdit.Password)
        self.contrasena.returnPressed.connect(self._aceptar)
        layout.addWidget(self.contrasena)

        self.error = QLabel(MENSAJE_VACIA)
        self.error.setProperty("tipo", "error")
        self.error.hide()
        layout.addWidget(self.error)

        self.aceptar = QPushButton("Aceptar")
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

        self.contrasena.setFocus()

    @staticmethod
    def _etiqueta(texto: str) -> QLabel:
        etiqueta = QLabel(texto)
        etiqueta.setProperty("tipo", "etiqueta")
        return etiqueta

    def _aceptar(self) -> None:
        # Vacía no se acepta: no llega a comprobarse ni cuenta como fallo
        if not self.contrasena.text():
            self.error.show()
            return
        self.accept()


def pedir_contrasena(padre: QWidget | None, titulo: str, pregunta: str,
                     etiqueta_comentario: str | None = None) -> tuple[str, str] | None:
    """Devuelve (comentario, contraseña), o None si se cancela."""
    dialogo = DialogoContrasena(padre, titulo, pregunta, etiqueta_comentario)
    try:
        if dialogo.exec() != QDialog.Accepted:
            return None
        comentario = dialogo.comentario.text() if dialogo.comentario is not None else ""
        return comentario, dialogo.contrasena.text()
    finally:
        dialogo.contrasena.clear()
        dialogo.deleteLater()
