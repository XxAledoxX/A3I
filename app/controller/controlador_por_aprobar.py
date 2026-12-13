"""Controlador de Por aprobar: lista las pendientes y aprueba o rechaza."""

from collections.abc import Callable

from app.controller import reautenticacion
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_por_aprobar import VistaPorAprobar

MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."


class ControladorPorAprobar:
    def __init__(self, vista: VistaPorAprobar, id_usuario: int, *, login: str,
                 cuenta_bloqueada: Callable[[], None]) -> None:
        self.vista = vista
        self.id_usuario = id_usuario
        # Login del usuario de la sesión, para volver a pedir su contraseña (RF-059)
        self.login = login
        self.cuenta_bloqueada = cuenta_bloqueada
        vista.abierta.connect(self.cargar)
        vista.actualizar_pedido.connect(self.cargar)
        vista.aprobacion_pedida.connect(self.aprobar)
        vista.rechazo_pedido.connect(self.rechazar)

    def cargar(self) -> None:
        try:
            filas = repositorio.por_aprobar(self.id_usuario)
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.mostrar_solicitudes(filas)

    def aprobar(self, id_solicitud: int, comentario: str, contrasena: str) -> None:
        if not reautenticacion.comprobar(self.login, contrasena, self.vista.mostrar_error,
                                         self.cuenta_bloqueada):
            return
        self._decidir(repositorio.aprobar_solicitud, id_solicitud, comentario, True)

    def rechazar(self, id_solicitud: int, comentario: str) -> None:
        self._decidir(repositorio.rechazar_solicitud, id_solicitud, comentario, False)

    def _decidir(self, decidir: Callable[[int, int, str], None], id_solicitud: int,
                 comentario: str, aprobada: bool) -> None:
        try:
            decidir(self.id_usuario, id_solicitud, comentario)
        except ErrorRegla as error:
            # Otro jefe la decidió antes o ya no está pendiente: se recarga la lista
            self.vista.mostrar_error(str(error))
            self.cargar()
            return
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.decision_hecha(aprobada)
        self.cargar()
