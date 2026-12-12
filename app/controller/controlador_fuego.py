"""Controlador del aviso de fuego de la cabecera (RF-042), para los tres perfiles."""

from functools import partial

from PySide6.QtCore import Signal

from app import config
from app.controller.controlador_panel import ControladorPanel
from app.model import repositorio


def _pedir_fuego(id_usuario: int) -> tuple[list[dict], list, list]:
    # El trabajador espera tres listas: las otras dos van vacías
    return repositorio.fuego_sectores(id_usuario), [], []


class ControladorFuego(ControladorPanel):
    """Mismo temporizador e hilo que el panel, pero pide el fuego de cada sector.

    Emite sectores_con_fuego con los sectores cuyo detector detecta fuego ahora.
    """

    sectores_con_fuego = Signal(list)

    def __init__(self, ventana, id_usuario: int) -> None:
        # El hilo solo recibe el id, nada de la pantalla
        super().__init__(ventana, partial(_pedir_fuego, id_usuario))
        # Como las alarmas (RNF-11): tiene que verse en menos de 2 s
        self.temporizador.setInterval(int(config.SEGUNDOS_REFRESCO_ALERTAS * 1000))

    def _mostrar(self, sectores: list[dict], *_) -> None:
        self.ocupado = False
        self.sectores_con_fuego.emit([s["sector"] for s in sectores if s["fuego"]])
        self.datos_recibidos.emit()
