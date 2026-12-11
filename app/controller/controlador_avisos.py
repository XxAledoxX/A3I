"""Controlador de los avisos de cuentas bloqueadas (RF-006)."""

from functools import partial

from PySide6.QtCore import Signal

from app.controller.controlador_panel import ControladorPanel
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos


def _pedir_avisos(id_usuario: int) -> tuple[list[dict], list[dict], list[dict]]:
    # El trabajador espera tres listas: las otras dos van vacías
    return repositorio.mis_notificaciones(id_usuario), [], []


class ControladorAvisos(ControladorPanel):
    """Mismo temporizador e hilo que el panel, pero pide los avisos sin leer.

    Emite avisos con la lista cada vez que llega.
    """

    avisos = Signal(list)

    def __init__(self, ventana, id_usuario: int) -> None:
        self.id_usuario = id_usuario
        # Lo que corre en el hilo solo recibe el id, nada de la pantalla
        super().__init__(ventana, partial(_pedir_avisos, id_usuario))

    def marcar_leido(self, id_notificacion: int) -> None:
        try:
            repositorio.marcar_notificacion_leida(self.id_usuario, id_notificacion)
        except ErrorBaseDatos:
            self.error_conexion.emit()
            return
        self.refrescar()

    def _mostrar(self, avisos: list[dict], *_) -> None:
        self.ocupado = False
        self.avisos.emit(avisos)
        self.datos_recibidos.emit()
