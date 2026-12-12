"""Controlador de la barrera y la cámara del panel de Seguridad (RF-065, RF-069)."""

from collections.abc import Callable

from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.panel_seguridad import PanelSeguridad

MENSAJE_SIN_ACCESOS = "No hay permisos de acceso aprobados para abrir la barrera."


class ControladorSeguridad:
    def __init__(self, panel: PanelSeguridad, id_usuario: int,
                 pedir_refresco: Callable[[], None] | None = None) -> None:
        self.panel = panel
        self.id_usuario = id_usuario
        # Para ver la barrera moverse sin esperar al refresco de 5 s
        self.pedir_refresco = pedir_refresco
        panel.barrera.abrir_pedido.connect(self.abrir)
        panel.barrera.cerrar_pedido.connect(self.cerrar)
        panel.camara.mover_pedido.connect(self.mover)
        self.cargar_camara()

    def _hacer(self, funcion, *args) -> bool:
        """Llama al repositorio y enseña el error si lo hay."""
        try:
            funcion(self.id_usuario, *args)
        except ErrorRegla as error:
            self.panel.mostrar_error(str(error))
            return False
        except ErrorBaseDatos:
            self.panel.mostrar_error(MENSAJE_SIN_CONEXION)
            return False
        self.panel.ocultar_error()
        return True

    def _refrescar(self) -> None:
        if self.pedir_refresco is not None:
            self.pedir_refresco()

    def abrir(self) -> None:
        try:
            accesos = repositorio.accesos_autorizados(self.id_usuario)
        except ErrorBaseDatos:
            self.panel.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        if not accesos:
            self.panel.mostrar_error(MENSAJE_SIN_ACCESOS)
            return
        id_solicitud = self.panel.elegir_acceso(accesos)
        if id_solicitud is None:
            return
        if self._hacer(repositorio.abrir_barrera, id_solicitud):
            self._refrescar()

    def cerrar(self) -> None:
        if self._hacer(repositorio.cerrar_barrera):
            self._refrescar()

    def cargar_camara(self) -> None:
        try:
            camara = repositorio.estado_camara(self.id_usuario)
        except ErrorBaseDatos:
            camara = None
        self.panel.camara.mostrar_camara(camara)

    def mover(self, giro: int, inclinacion: int, zoom: int) -> None:
        if self._hacer(repositorio.mover_camara, giro, inclinacion, zoom):
            self.cargar_camara()
