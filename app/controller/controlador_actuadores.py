"""Controlador de la vista de actuadores: envía las consignas a la BD."""

from collections.abc import Callable

from app import config
from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_actuadores import VistaActuadores


class ControladorActuadores:
    def __init__(self, vista: VistaActuadores, id_usuario: int,
                 pedir_refresco: Callable[[], None] | None = None) -> None:
        self.vista = vista
        self.id_usuario = id_usuario
        # Tras enviar, para que la flecha empiece a moverse sin esperar al refresco
        self.pedir_refresco = pedir_refresco
        vista.poner_paso_simulador(config.SEGUNDOS_SIMULADOR)
        vista.consigna_pedida.connect(self.enviar)

    def enviar(self, nombre: str, valor: int) -> None:
        try:
            repositorio.fijar_consigna(self.id_usuario, nombre, valor)
        except ErrorRegla as error:
            self.vista.mostrar_error(str(error))
            return
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.consigna_enviada(nombre, valor)
        if self.pedir_refresco is not None:
            self.pedir_refresco()
