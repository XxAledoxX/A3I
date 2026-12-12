"""Controlador de la excepción de Tech con el detector de llama (RF-043)."""

from collections.abc import Callable

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.panel_equipos import PanelEquipos

MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."
HECHO = {"mantenimiento": "Detector en mantenimiento. Se ha avisado a los jefes.",
         "operativo": "Detector operativo. Se ha avisado a los jefes."}


class ControladorLlama:
    def __init__(self, panel: PanelEquipos, id_usuario: int,
                 refrescar: Callable[[], None] | None = None) -> None:
        self.panel = panel
        self.id_usuario = id_usuario
        # Para ver el estado nuevo sin esperar al siguiente refresco
        self.refrescar = refrescar
        panel.cambio_llama_pedido.connect(self.cambiar)

    def cambiar(self, dispositivo: str, estado: str, motivo: str) -> None:
        try:
            repositorio.cambiar_estado_llama(self.id_usuario, dispositivo, estado, motivo)
        except ErrorRegla as error:
            self.panel.mostrar_error_llama(str(error))
            return
        except ErrorBaseDatos:
            self.panel.mostrar_error_llama(MENSAJE_SIN_CONEXION)
            return
        self.panel.mostrar_hecho_llama(HECHO[estado])
        if self.refrescar is not None:
            self.refrescar()
