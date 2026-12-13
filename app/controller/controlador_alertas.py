"""Controlador de avisos y alarmas: refresca el tablero cada segundo (RF-017, RNF-11)
y lleva los botones de cada alerta a la BD (RF-040)."""

from collections.abc import Callable
from datetime import datetime
from functools import partial

from PySide6.QtCore import Signal

from app import config
from app.controller.controlador_panel import ControladorPanel
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_alertas import VistaAlertas

MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."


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
        # Los botones (RF-040) se usan desde la pantalla, no desde el hilo
        self.id_usuario = id_usuario
        super().__init__(vista, partial(_pedir_alertas, self.consulta))
        vista.horas_cambiadas.connect(self.cambiar_horas)
        vista.empleados_pedidos.connect(self.pedir_empleados)
        vista.asignacion_pedida.connect(self.asignar)
        vista.terminar_pedido.connect(self.terminar)
        vista.resolucion_pedida.connect(self.resolver)
        vista.devolucion_pedida.connect(self.devolver)
        vista.solicitud_pedida.connect(self.crear_solicitud)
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

    def pedir_empleados(self, id_alerta: int) -> None:
        try:
            empleados = repositorio.empleados_asignables(self.id_usuario, id_alerta)
        except ErrorRegla as error:
            self.panel.mostrar_error(str(error))
            return
        except ErrorBaseDatos:
            self.panel.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.panel.elegir_encargado(id_alerta, empleados)

    def asignar(self, id_alerta: int, id_encargado: int) -> None:
        self._accion(lambda: repositorio.asignar_alerta(self.id_usuario, id_alerta, id_encargado),
                     "Alerta asignada.")

    def terminar(self, id_alerta: int) -> None:
        self._accion(lambda: repositorio.terminar_alerta(self.id_usuario, id_alerta),
                     "Alerta terminada: queda por revisar.")

    def resolver(self, id_alerta: int) -> None:
        self._accion(lambda: repositorio.resolver_alerta(self.id_usuario, id_alerta),
                     "Alerta resuelta.")

    def devolver(self, id_alerta: int, motivo: str) -> None:
        self._accion(lambda: repositorio.devolver_alerta(self.id_usuario, id_alerta, motivo),
                     "Alerta devuelta al encargado.")

    def crear_solicitud(self, id_alerta: int, prioridad: str, motivo: str,
                        duracion_min: int) -> None:
        self._accion(lambda: repositorio.crear_solicitud_alerta(
            self.id_usuario, id_alerta, prioridad, motivo, duracion_min),
            "Solicitud de revisión creada.")

    def _accion(self, hacer: Callable[[], object], hecho: str) -> None:
        """Hace la acción en la BD, enseña cómo ha ido y refresca el tablero."""
        try:
            hacer()
        except ErrorRegla as error:
            # Otro se adelantó o no se cumple una regla: el mensaje es el de la BD
            self.panel.mostrar_error(str(error))
        except ErrorBaseDatos:
            self.panel.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        else:
            self.panel.mostrar_hecho(hecho)
        self.refrescar()
