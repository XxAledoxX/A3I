"""Controlador de las alarmas de acceso: las refresca cada 5 s y las marca (RF-071)."""

from datetime import datetime

from app.controller.controlador_panel import ControladorPanel
from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_alarmas_acceso import VistaAlarmasAcceso


class ControladorAlarmasAcceso(ControladorPanel):
    """Mismo temporizador e hilo que el panel, pero pide las alarmas de acceso."""

    def __init__(self, vista: VistaAlarmasAcceso, id_usuario: int) -> None:
        self.id_usuario = id_usuario
        # El trabajador espera tres listas: las otras dos van vacías
        super().__init__(vista, lambda: (self._pedir_alarmas(), [], []))
        vista.atender_pedido.connect(self.atender)

    def _pedir_alarmas(self) -> list[dict]:
        return repositorio.alarmas_acceso(self.id_usuario)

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
