"""Controlador de las alarmas de acceso: las refresca cada 5 s y las marca (RF-071)."""

from datetime import datetime
from functools import partial

from app.controller.controlador_panel import ControladorPanel
from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_alarmas_acceso import VistaAlarmasAcceso


def _pedir_alarmas(id_usuario: int) -> tuple[list[dict], list[dict], list[dict]]:
    # El trabajador espera tres listas: las otras dos van vacías
    return repositorio.alarmas_acceso(id_usuario), [], []


class ControladorAlarmasAcceso(ControladorPanel):
    """Mismo temporizador e hilo que el panel, pero pide las alarmas de acceso."""

    def __init__(self, vista: VistaAlarmasAcceso, id_usuario: int) -> None:
        self.id_usuario = id_usuario
        # Lo que corre en el hilo solo recibe el id, nada de la pantalla
        super().__init__(vista, partial(_pedir_alarmas, id_usuario))
        vista.atender_pedido.connect(self.atender)

    def atender(self, id_alarma: int) -> None:
        try:
            repositorio.atender_alarma_acceso(self.id_usuario, id_alarma)
        except ErrorRegla as error:
            self.panel.mostrar_error(str(error))
        except ErrorBaseDatos:
            self.panel.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        else:
            self.panel.ocultar_error()
        # También tras un error: si otro ya la atendió, la lista se pone al día
        self.refrescar()

    def _mostrar(self, alarmas: list[dict], *_) -> None:
        self.ocupado = False
        self.panel.mostrar_alarmas(alarmas, datetime.now().strftime("%H:%M:%S"))
        self.datos_recibidos.emit()
