"""Controlador del aviso de fuego de la cabecera (RF-042), para los tres perfiles."""

from PySide6.QtCore import Signal

from app import config
from app.controller.controlador_panel import ControladorPanel
from app.model import repositorio


class ControladorFuego(ControladorPanel):
    """Mismo temporizador e hilo que el panel, pero pide el fuego de cada sector.

    Emite sectores_con_fuego con los sectores cuyo detector detecta fuego ahora.
    """

    sectores_con_fuego = Signal(list)

    def __init__(self, ventana, id_usuario: int) -> None:
        self.id_usuario = id_usuario
        super().__init__(ventana, self._pedir_fuego)
        # Como las alarmas (RNF-11): tiene que verse en menos de 2 s
        self.temporizador.setInterval(int(config.SEGUNDOS_REFRESCO_ALERTAS * 1000))

    def _pedir_fuego(self) -> tuple[list[dict], list, list]:
        # El trabajador espera tres listas: las otras dos van vacías
        return repositorio.fuego_sectores(self.id_usuario), [], []

    def _mostrar(self, sectores: list[dict], *_) -> None:
        self.ocupado = False
        self.sectores_con_fuego.emit([s["sector"] for s in sectores if s["fuego"]])
        self.datos_recibidos.emit()
