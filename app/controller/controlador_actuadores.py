"""Controlador de la vista de actuadores: envía las consignas a la BD."""

from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_actuadores import VistaActuadores


class ControladorActuadores:
    def __init__(self, vista: VistaActuadores, id_usuario: int) -> None:
        self.vista = vista
        self.id_usuario = id_usuario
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
