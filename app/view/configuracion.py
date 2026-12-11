"""Diálogo «Configurar equipo» de Tech (RF-091): umbrales de una variable o bandas
y velocidad de un actuador."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.view.panel_equipos import ETIQUETAS_DISPOSITIVO
from app.view.panel_planta import ETIQUETAS_VARIABLE

TEXTO_CONFIGURAR = "Configurar equipo"


def texto_fila(fila: dict) -> str:
    equipo = ETIQUETAS_DISPOSITIVO.get(fila["dispositivo"], fila["dispositivo"])
    if fila["variable"] is None:
        return f"{equipo} · bandas y velocidad"
    return f"{equipo} · {ETIQUETAS_VARIABLE.get(fila['variable'], fila['variable'])}"


def _numero(minimo: float, maximo: float, decimales: int = 2) -> QDoubleSpinBox:
    caja = QDoubleSpinBox()
    caja.setRange(minimo, maximo)
    caja.setDecimals(decimales)
    return caja


def _entero(minimo: int, maximo: int, sufijo: str = "") -> QSpinBox:
    caja = QSpinBox()
    caja.setRange(minimo, maximo)
    caja.setSuffix(sufijo)
    return caja


class DialogoConfiguracion(QDialog):
    """Elige qué cambiar y enseña sus valores actuales."""

    def __init__(self, padre: QWidget | None, filas: list[dict]) -> None:
        super().__init__(padre)
        self.setWindowTitle(TEXTO_CONFIGURAR)
        self.filas = filas
        layout = QVBoxLayout(self)

        self.selector = QComboBox()
        for fila in filas:
            self.selector.addItem(texto_fila(fila))
        layout.addWidget(self.selector)

        self.caja_variable = QWidget()
        formulario = QFormLayout(self.caja_variable)
        self.minimo = _numero(-99999, 99999)
        self.maximo = _numero(-99999, 99999)
        formulario.addRow("Mínimo normal", self.minimo)
        formulario.addRow("Máximo normal", self.maximo)
        layout.addWidget(self.caja_variable)

        self.caja_actuador = QWidget()
        formulario = QFormLayout(self.caja_actuador)
        self.max_normal = _entero(0, 100, " %")
        self.max_restringida = _entero(0, 100, " %")
        self.velocidad = _entero(1, 100, " pts/s")
        formulario.addRow("Fin de la banda normal", self.max_normal)
        formulario.addRow("Fin de la banda restringida", self.max_restringida)
        formulario.addRow("Velocidad", self.velocidad)
        layout.addWidget(self.caja_actuador)

        aviso = QLabel("El cambio gasta el permiso: solo se puede hacer una vez.")
        aviso.setWordWrap(True)
        layout.addWidget(aviso)

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)

        self.selector.currentIndexChanged.connect(self._elegir)
        self._elegir(0)

    def _elegir(self, indice: int) -> None:
        fila = self.filas[indice]
        es_variable = fila["variable"] is not None
        self.caja_variable.setVisible(es_variable)
        self.caja_actuador.setVisible(not es_variable)
        if es_variable:
            self.minimo.setValue(float(fila["minimo_normal"]))
            self.maximo.setValue(float(fila["maximo_normal"]))
        else:
            self.max_normal.setValue(fila["max_normal"])
            self.max_restringida.setValue(fila["max_restringida"])
            self.velocidad.setValue(fila["velocidad"])

    def valores(self) -> tuple[dict, dict]:
        """La fila elegida y los valores nuevos."""
        fila = self.filas[self.selector.currentIndex()]
        if fila["variable"] is not None:
            return fila, {"minimo": self.minimo.value(), "maximo": self.maximo.value()}
        return fila, {"max_normal": self.max_normal.value(),
                      "max_restringida": self.max_restringida.value(),
                      "velocidad": self.velocidad.value()}


def pedir_configuracion(padre: QWidget, filas: list[dict]) -> tuple[dict, dict] | None:
    dialogo = DialogoConfiguracion(padre, filas)
    if dialogo.exec() != QDialog.Accepted:
        return None
    return dialogo.valores()
