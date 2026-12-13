"""Botón «Marcar a revisar» de los paneles y su diálogo (RF-048)."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from app.view.panel_equipos import ETIQUETAS_DISPOSITIVO
from app.view.panel_planta import ETIQUETAS_SECTOR

TEXTO_BOTON = "Marcar a revisar"
# Solo se pueden marcar los que están funcionando
MARCABLES = ("operativo", "sin_conexion")


def poner_boton_revision(panel: QWidget) -> QPushButton:
    return poner_boton(panel, TEXTO_BOTON)


def poner_boton(panel: QWidget, texto: str) -> QPushButton:
    """Pone un botón en la fila del título del panel, antes de «Última actualización»."""
    boton = QPushButton(texto)
    boton.setProperty("tipo", "secundario")
    # Así no hay que tocar cada panel: la fila es la que tiene la etiqueta actualizado
    for i in range(panel.layout().count()):
        fila = panel.layout().itemAt(i).layout()
        if isinstance(fila, QHBoxLayout) and fila.indexOf(panel.actualizado) >= 0:
            fila.insertWidget(fila.indexOf(panel.actualizado), boton)
            break
    return boton


def texto_equipo(equipo: dict) -> str:
    nombre = ETIQUETAS_DISPOSITIVO.get(equipo["nombre"], equipo["nombre"])
    return f"{nombre} · {ETIQUETAS_SECTOR.get(equipo['sector'], equipo['sector'])}"


def pedir_revision(padre: QWidget, equipos: list[dict]) -> tuple[str, str] | None:
    """Pregunta qué equipo y por qué. Devuelve (dispositivo, motivo) o None."""
    dialogo = QDialog(padre)
    dialogo.setWindowTitle(TEXTO_BOTON)
    formulario = QFormLayout(dialogo)
    selector = QComboBox()
    for equipo in equipos:
        selector.addItem(texto_equipo(equipo), equipo["nombre"])
    motivo = QLineEdit()
    motivo.setMaxLength(255)
    motivo.setPlaceholderText("Qué le pasa al equipo")
    formulario.addRow("Equipo", selector)
    formulario.addRow("Motivo", motivo)
    botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    botones.accepted.connect(dialogo.accept)
    botones.rejected.connect(dialogo.reject)
    formulario.addRow(botones)
    if dialogo.exec() != QDialog.Accepted:
        return None
    return selector.currentData(), motivo.text()


def avisar(padre: QWidget, texto: str, error: bool = False) -> None:
    if error:
        QMessageBox.warning(padre, TEXTO_BOTON, texto)
    else:
        QMessageBox.information(padre, TEXTO_BOTON, texto)
