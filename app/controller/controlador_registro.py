"""Controlador del registro de auditoría: pide a la BD lo que filtra la vista (RF-089)."""

from datetime import datetime

from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_registro import VistaRegistro


class ControladorRegistro:
    def __init__(self, vista: VistaRegistro, id_usuario: int) -> None:
        self.vista = vista
        self.id_usuario = id_usuario
        vista.consulta_pedida.connect(self.consultar)

    def consultar(self, login: str | None, accion: str | None, desde: datetime,
                  hasta: datetime) -> None:
        try:
            filas = repositorio.consultar_registro(self.id_usuario, login, accion, desde, hasta)
        except ErrorRegla as error:
            self.vista.mostrar_error(str(error))
            return
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.mostrar_registro(filas)
