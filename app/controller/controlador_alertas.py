"""Controlador de avisos y alarmas: refresca el tablero cada segundo (RF-017, RNF-11)."""

from datetime import datetime
from functools import partial

from PySide6.QtCore import Signal

from app import config
from app.controller.controlador_panel import ControladorPanel
from app.model import repositorio
from app.view.vista_alertas import VistaAlertas


def _pedir_alertas(consulta: dict) -> tuple[list[dict], list[dict], list[dict]]:
    # El trabajador espera tres listas: las otras dos van vacías
    return repositorio.alertas_usuario(consulta["id_usuario"], consulta["horas"]), [], []


class ControladorAlertas(ControladorPanel):
    """Mismo temporizador, hilo y señales que el panel, pero pide las alertas.

    Emite alarmas_activas con las variables que tienen una alarma sin resolver.
    """

    alarmas_activas = Signal(list)

    def __init__(self, vista: VistaAlertas, id_usuario: int) -> None:
        # Lo que lee el hilo: solo datos, nada de la pantalla
        self.consulta = {"id_usuario": id_usuario, "horas": config.HORAS_ALERTAS_RESUELTAS}
        super().__init__(vista, partial(_pedir_alertas, self.consulta))
        vista.horas_cambiadas.connect(self.cambiar_horas)
        # RNF-11: la alarma tiene que verse en menos de 2 s
        self.temporizador.setInterval(int(config.SEGUNDOS_REFRESCO_ALERTAS * 1000))

    def cambiar_horas(self, horas: int) -> None:
        self.consulta["horas"] = horas
        self.refrescar()

    def _mostrar(self, alertas: list[dict], *_) -> None:
        self.ocupado = False
        self.panel.mostrar_alertas(alertas, datetime.now().strftime("%H:%M:%S"))
        variables = [a["variable"] for a in alertas
                     if a["tipo"] == "alarma" and a["estado"] != "resuelta"]
        self.alarmas_activas.emit(list(dict.fromkeys(variables)))
        self.datos_recibidos.emit()
