"""Actuadores de Científicos: consigna, posición y estado, solo lectura."""

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.view.panel_equipos import ETIQUETAS_DISPOSITIVO
from app.view.panel_planta import poner_estado
from app.view.panel_seguridad import TarjetaActuador

MENSAJE_VACIA = "No tienes actuadores a tu cargo."
COLUMNAS_REJILLA = 3

# Los dos con "neutro": moverse no es un aviso
MOVIMIENTOS = {
    "inmovil": ("neutro", "Inmóvil"),
    "en_movimiento": ("neutro", "En movimiento"),
}


class TarjetaActuadorPlanta(TarjetaActuador):
    """Añade la posición, la consigna y el movimiento a la tarjeta de Seguridad."""

    def __init__(self, nombre: str) -> None:
        super().__init__(ETIQUETAS_DISPOSITIVO.get(nombre, nombre))
        self.posicion = QLabel("—")
        self.posicion.setProperty("tipo", "valor")
        self.consigna = QLabel()
        self.consigna.setProperty("tipo", "nota")
        self.movimiento = QLabel()
        fila_movimiento = QHBoxLayout()
        fila_movimiento.addWidget(self.movimiento)
        fila_movimiento.addStretch()

        self.layout_tarjeta.insertWidget(1, self.posicion)
        self.layout_tarjeta.insertWidget(2, self.consigna)
        self.layout_tarjeta.insertLayout(3, fila_movimiento)
        self.layout_tarjeta.addStretch()

    def actualizar(self, actuador: dict | None) -> None:
        super().actualizar(actuador)
        if actuador is None:
            return
        self.posicion.setText(f"{actuador['posicion']} %")
        self.consigna.setText(f"Consigna {actuador['consigna']} %")
        movimiento = actuador["movimiento"]
        poner_estado(self.movimiento, *MOVIMIENTOS.get(movimiento, ("neutro", movimiento)))


class VistaActuadores(QWidget):
    """Una tarjeta por actuador. El controlador del panel le pasa los datos con
    mostrar_actuadores en cada refresco."""

    def __init__(self, titulo: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)

        etiqueta = QLabel(titulo)
        etiqueta.setProperty("tipo", "titulo")
        layout.addWidget(etiqueta)

        self.vacia = QLabel(MENSAJE_VACIA)
        self.vacia.setProperty("tipo", "nota")
        self.vacia.hide()
        layout.addWidget(self.vacia)

        self.rejilla = QGridLayout()
        self.rejilla.setSpacing(16)
        layout.addLayout(self.rejilla)
        layout.addStretch()

        # Por nombre del actuador; se crean la primera vez que llegan
        self.tarjetas: dict[str, TarjetaActuadorPlanta] = {}

    def mostrar_actuadores(self, actuadores: list[dict]) -> None:
        """Actualiza las tarjetas sin crearlas de nuevo; oculta las que ya no llegan."""
        self.vacia.setVisible(not actuadores)
        nombres = set()
        for actuador in actuadores:
            nombre = actuador["nombre"]
            nombres.add(nombre)
            tarjeta = self.tarjetas.get(nombre)
            if tarjeta is None:
                tarjeta = TarjetaActuadorPlanta(nombre)
                fila, columna = divmod(len(self.tarjetas), COLUMNAS_REJILLA)
                self.rejilla.addWidget(tarjeta, fila, columna)
                self.tarjetas[nombre] = tarjeta
            tarjeta.actualizar(actuador)
            tarjeta.show()
        for nombre, tarjeta in self.tarjetas.items():
            if nombre not in nombres:
                tarjeta.hide()


if __name__ == "__main__":
    # Demo con datos inventados: python -m app.view.vista_actuadores
    import sys

    from PySide6.QtWidgets import QApplication

    from app.view.estilos import aplicar_estilos

    app = QApplication(sys.argv)
    aplicar_estilos(app)
    vista = VistaActuadores("Actuadores")
    vista.mostrar_actuadores([
        {"nombre": "turbina", "sector": "critico", "posicion": 40, "consigna": 60,
         "movimiento": "en_movimiento", "estado": "operativo"},
        {"nombre": "bomba_agua", "sector": "cientifico", "posicion": 80, "consigna": 80,
         "movimiento": "inmovil", "estado": "operativo"},
        {"nombre": "humidificador", "sector": "cientifico", "posicion": 0, "consigna": 0,
         "movimiento": "inmovil", "estado": "a_revisar"},
    ])
    vista.resize(1134, 700)
    vista.show()
    sys.exit(app.exec())
