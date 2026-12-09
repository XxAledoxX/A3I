"""Panel de Seguridad: detector de llama, barrera y cámara."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.view.dialogo_accesos import DialogoAccesos
from app.view.panel_planta import ETIQUETAS_SECTOR, TarjetaVariable, poner_estado
from app.view.video_camara import VideoCamara

# Estado del equipo: (estado de la etiqueta, texto)
ESTADOS_EQUIPO = {
    "operativo": ("ok", "Operativo"),
    "a_revisar": ("aviso", "A revisar"),
    "mantenimiento": ("neutro", "En mantenimiento"),
    "sin_conexion": ("neutro", "Sin conexión"),
}


def texto_barrera(actuador: dict) -> str:
    """Abierta o cerrada según la posición (la barrera solo usa 0 o 100)."""
    if actuador["movimiento"] == "en_movimiento":
        return "En movimiento"
    return "Abierta" if actuador["posicion"] == 100 else "Cerrada"


def estado_equipo(actuador: dict | None) -> tuple[str, str]:
    if actuador is None:
        return "neutro", "Sin datos"
    return ESTADOS_EQUIPO.get(actuador["estado"], ("neutro", actuador["estado"]))


class TarjetaActuador(QFrame):
    """Tarjeta con el nombre, el sector y el estado del equipo."""

    def __init__(self, nombre: str) -> None:
        super().__init__()
        self.setProperty("tipo", "tarjeta")
        self.nombre = nombre
        self.layout_tarjeta = QVBoxLayout(self)
        self.layout_tarjeta.setContentsMargins(18, 16, 18, 16)
        self.layout_tarjeta.setSpacing(8)

        self.titulo = QLabel(nombre)
        self.titulo.setProperty("tipo", "etiqueta")
        self.estado = QLabel()
        self.fila_estado = QHBoxLayout()
        self.fila_estado.addWidget(self.estado)
        self.fila_estado.addStretch()

        self.layout_tarjeta.addWidget(self.titulo)
        self.layout_tarjeta.addLayout(self.fila_estado)

    def actualizar(self, actuador: dict | None) -> None:
        if actuador is not None:
            sector = ETIQUETAS_SECTOR.get(actuador["sector"], actuador["sector"])
            self.titulo.setText(f"{self.nombre} · {sector}")
        poner_estado(self.estado, *estado_equipo(actuador))


class TarjetaBarrera(TarjetaActuador):
    """Emite abrir_pedido o cerrar_pedido según hacia dónde va la barrera."""

    abrir_pedido = Signal()
    cerrar_pedido = Signal()

    def __init__(self) -> None:
        super().__init__("Barrera")
        self.abriendo = False
        self.posicion = QLabel("—")
        self.posicion.setProperty("tipo", "valor")
        self.boton = QPushButton("Abrir barrera")
        self.boton.setProperty("tipo", "primario")
        self.boton.setEnabled(False)
        self.boton.clicked.connect(self._pulsar)
        self.layout_tarjeta.insertWidget(1, self.posicion)
        self.layout_tarjeta.addStretch()
        self.layout_tarjeta.addWidget(self.boton)
        self.actualizar(None)

    def actualizar(self, actuador: dict | None) -> None:
        super().actualizar(actuador)
        self.boton.setEnabled(actuador is not None)
        if actuador is None:
            return
        self.posicion.setText(texto_barrera(actuador))
        # Con la consigna, el botón ya cambia mientras se mueve
        self.abriendo = actuador.get("consigna", actuador["posicion"]) == 100
        self.boton.setText("Cerrar barrera" if self.abriendo else "Abrir barrera")

    def _pulsar(self) -> None:
        if self.abriendo:
            self.cerrar_pedido.emit()
        else:
            self.abrir_pedido.emit()


def texto_camara(camara: dict) -> str:
    return (f"Giro {camara['giro']}° · Inclinación {camara['inclinacion']}° · "
            f"Zoom {camara['zoom']}x")


def _selector(minimo: int, maximo: int, sufijo: str) -> QSpinBox:
    selector = QSpinBox()
    selector.setRange(minimo, maximo)
    selector.setSuffix(sufijo)
    return selector


class TarjetaCamara(TarjetaActuador):
    """Vídeo y controles de orientación y zoom. Emite mover_pedido(giro, inclinación, zoom)."""

    mover_pedido = Signal(int, int, int)

    def __init__(self) -> None:
        super().__init__("Cámara")
        self.video = VideoCamara()
        self.layout_tarjeta.insertWidget(1, self.video, 1)

        # Los límites también los comprueba la BD (023)
        self.giro = _selector(-90, 90, "°")
        self.inclinacion = _selector(-30, 30, "°")
        self.zoom = _selector(1, 4, "x")
        self.boton_mover = QPushButton("Mover cámara")
        self.boton_mover.setProperty("tipo", "secundario")
        self.boton_mover.setEnabled(False)
        self.boton_mover.clicked.connect(self._pedir_mover)
        controles = QHBoxLayout()
        for texto, selector in (("Giro", self.giro), ("Inclinación", self.inclinacion),
                                ("Zoom", self.zoom)):
            controles.addWidget(QLabel(texto))
            controles.addWidget(selector)
            controles.addSpacing(8)
        controles.addStretch()
        controles.addWidget(self.boton_mover)
        self.layout_tarjeta.insertLayout(2, controles)

        self.orientacion = QLabel()
        self.orientacion.setProperty("tipo", "nota")
        self.layout_tarjeta.insertWidget(3, self.orientacion)
        self.actualizar(None)

    def actualizar(self, actuador: dict | None) -> None:
        super().actualizar(actuador)
        self.video.poner_senal(actuador is not None and actuador["estado"] == "operativo")

    def mostrar_camara(self, camara: dict | None) -> None:
        """Pone los controles en la orientación guardada en la BD."""
        self.boton_mover.setEnabled(camara is not None)
        if camara is None:
            self.orientacion.setText("")
            return
        self.giro.setValue(camara["giro"])
        self.inclinacion.setValue(camara["inclinacion"])
        self.zoom.setValue(camara["zoom"])
        self.orientacion.setText(texto_camara(camara))
        self.video.orientar(camara["giro"], camara["inclinacion"], camara["zoom"])

    def _pedir_mover(self) -> None:
        self.mover_pedido.emit(self.giro.value(), self.inclinacion.value(), self.zoom.value())


class PanelSeguridad(QWidget):
    """Recibe los datos del controlador con mostrar_lecturas() y mostrar_actuadores()."""

    def __init__(self, titulo: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)

        cabecera = QHBoxLayout()
        etiqueta = QLabel(titulo)
        etiqueta.setProperty("tipo", "titulo")
        self.actualizado = QLabel()
        self.actualizado.setProperty("tipo", "nota")
        cabecera.addWidget(etiqueta)
        cabecera.addStretch()
        cabecera.addWidget(self.actualizado)
        layout.addLayout(cabecera)

        self.mensaje = QLabel()
        self.mensaje.setProperty("tipo", "error")
        self.mensaje.setWordWrap(True)
        self.mensaje.hide()
        layout.addWidget(self.mensaje)

        self.llama = TarjetaVariable("llama")
        self.barrera = TarjetaBarrera()
        self.camara = TarjetaCamara()

        izquierda = QVBoxLayout()
        izquierda.setSpacing(16)
        izquierda.addWidget(self.llama)
        izquierda.addWidget(self.barrera, 1)

        fila = QHBoxLayout()
        fila.setSpacing(16)
        fila.addLayout(izquierda, 1)
        fila.addWidget(self.camara, 2)
        layout.addLayout(fila)
        layout.addStretch()

    def mostrar_lecturas(self, lecturas: list[dict], hora: str = "") -> None:
        """De las lecturas solo usa la llama."""
        llama = next((x for x in lecturas if x["variable"] == "llama"), None)
        self.llama.actualizar(llama)
        if hora:
            self.actualizado.setText(f"Última actualización {hora}")

    def mostrar_actuadores(self, actuadores: list[dict]) -> None:
        por_nombre = {a["nombre"]: a for a in actuadores}
        self.barrera.actualizar(por_nombre.get("barrera"))
        self.camara.actualizar(por_nombre.get("camara"))
        if "barrera" in por_nombre:
            self.camara.video.poner_barrera(por_nombre["barrera"]["posicion"])

    def mostrar_error(self, texto: str) -> None:
        self.mensaje.setText(texto)
        self.mensaje.show()

    def ocultar_error(self) -> None:
        self.mensaje.hide()

    def elegir_acceso(self, accesos: list[dict]) -> int | None:
        """Pregunta con qué permiso se abre; None si se cancela."""
        dialogo = DialogoAccesos(self, accesos)
        if dialogo.exec() != QDialog.Accepted:
            return None
        return dialogo.elegido()


if __name__ == "__main__":
    # Demo con datos inventados: python -m app.view.panel_seguridad
    import sys
    from datetime import datetime

    from PySide6.QtWidgets import QApplication

    from app.view.estilos import aplicar_estilos

    ahora = datetime.now()
    app = QApplication(sys.argv)
    aplicar_estilos(app)
    panel = PanelSeguridad("Cámaras")
    panel.mostrar_lecturas([{"variable": "llama", "unidad": "", "valor": 0,
                             "fecha_hora": ahora, "minimo_normal": None,
                             "maximo_normal": None, "sector": "critico"}],
                           ahora.strftime("%H:%M:%S"))
    panel.mostrar_actuadores([
        {"nombre": "barrera", "sector": "general", "posicion": 0,
         "movimiento": "inmovil", "estado": "operativo"},
        {"nombre": "camara", "sector": "general", "posicion": 0,
         "movimiento": "inmovil", "estado": "operativo"},
    ])
    panel.resize(1134, 700)
    panel.show()
    sys.exit(app.exec())
