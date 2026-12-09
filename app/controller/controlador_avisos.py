"""Controlador de los avisos de cuentas bloqueadas (RF-006)."""

from PySide6.QtCore import Signal

from app.controller.controlador_panel import ControladorPanel
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos


class ControladorAvisos(ControladorPanel):
    """Mismo temporizador e hilo que el panel, pero pide los avisos sin leer.

    Emite avisos con la lista cada vez que llega.
    """

    avisos = Signal(list)

    def __init__(self, ventana, id_usuario: int) -> None:
        self.id_usuario = id_usuario
        # El trabajador espera tres listas: las otras dos van vacías
        super().__init__(ventana, lambda: (self._pedir_avisos(), [], []))

    def _pedir_avisos(self) -> list[dict]:
        return repositorio.mis_notificaciones(self.id_usuario)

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
