"""Controlador de Cuentas (Tech): lista las bloqueadas, pide su desbloqueo y desbloquea (RF-084)."""

from collections.abc import Callable

from app.controller import reautenticacion
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_cuentas import VistaCuentas

MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."


class ControladorCuentas:
    def __init__(self, vista: VistaCuentas, id_usuario: int, *, login: str,
                 cuenta_bloqueada: Callable[[], None]) -> None:
        self.vista = vista
        self.id_usuario = id_usuario
        # Login del usuario de la sesión, para volver a pedir su contraseña (RF-059)
        self.login = login
        self.cuenta_bloqueada = cuenta_bloqueada
        vista.abierta.connect(self.cargar)
        vista.actualizar_pedido.connect(self.cargar)
        vista.peticion_pedida.connect(self.pedir)
        vista.desbloqueo_pedido.connect(self.desbloquear)

    def cargar(self) -> None:
        try:
            filas = repositorio.cuentas_bloqueadas(self.id_usuario)
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.mostrar_cuentas(filas)

    def pedir(self, login: str, prioridad: str, motivo: str, duracion_min: int) -> None:
        try:
            repositorio.crear_desbloqueo(self.id_usuario, login, prioridad, motivo, duracion_min)
        except ErrorRegla as error:
            # Ya pedida o ya desbloqueada mientras la lista estaba abierta
            self.vista.mostrar_error(str(error))
            self.cargar()
            return
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.peticion_enviada()
        self.cargar()

    def desbloquear(self, login: str, id_solicitud: int, fase: str, contrasena: str) -> None:
        """Con la contraseña correcta: empieza el permiso si hace falta y desbloquea.
        Si el desbloqueo falla, el permiso queda en ejecución y se puede volver a pulsar."""
        if not reautenticacion.comprobar(self.login, contrasena, self.vista.mostrar_error,
                                         self.cuenta_bloqueada):
            return
        try:
            if fase == "autorizada":
                repositorio.iniciar_permiso(self.id_usuario, id_solicitud)
            repositorio.desbloquear_cuenta(self.id_usuario, login)
        except ErrorRegla as error:
            self.vista.mostrar_error(str(error))
            self.cargar()
            return
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.cuenta_desbloqueada()
        self.cargar()
