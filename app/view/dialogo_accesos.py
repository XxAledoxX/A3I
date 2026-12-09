"""Elegir el permiso de acceso de quien va a pasar la barrera (RF-069)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.view.panel_planta import ETIQUETAS_SECTOR


def texto_acceso(acceso: dict) -> str:
    sector = ETIQUETAS_SECTOR.get(acceso["sector"], acceso["sector"])
    hasta = acceso["fecha_limite"].strftime("%H:%M")
    return f"{acceso['solicitante']} ({acceso['login']}) · {sector} · hasta las {hasta}"


class DialogoAccesos(QDialog):
    """Lista de permisos sin usar; elegido() da el id de la solicitud."""

    def __init__(self, padre: QWidget | None, accesos: list[dict]) -> None:
        super().__init__(padre)
        self.setWindowTitle("Abrir barrera")
        self.setModal(True)
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)
        texto = QLabel("¿Quién va a pasar? Cada permiso abre la barrera una sola vez.")
        texto.setWordWrap(True)
        layout.addWidget(texto)

        self.lista = QListWidget()
        for acceso in accesos:
            fila = QListWidgetItem(texto_acceso(acceso))
            fila.setData(Qt.UserRole, acceso["id_solicitud"])
            self.lista.addItem(fila)
        self.lista.setCurrentRow(0)
        self.lista.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self.lista)

        self.abrir = QPushButton("Abrir")
        self.abrir.setProperty("tipo", "primario")
        self.abrir.setDefault(True)
        self.abrir.clicked.connect(self.accept)
        self.cancelar = QPushButton("Cancelar")
        self.cancelar.clicked.connect(self.reject)
        botones = QHBoxLayout()
        botones.addStretch()
        botones.addWidget(self.cancelar)
        botones.addWidget(self.abrir)
        layout.addLayout(botones)

    def elegido(self) -> int | None:
        fila = self.lista.currentItem()
        return fila.data(Qt.UserRole) if fila is not None else None
