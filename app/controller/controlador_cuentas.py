"""Controlador de Cuentas (Tech): lista las cuentas, pide su desbloqueo, baja,
reactivación o cambio de nivel y lo hace con el permiso aprobado (RF-084, RF-083, RF-026)."""

from collections.abc import Callable

from app.controller import reautenticacion
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_cuentas import VistaCuentas

MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."

# Función del repositorio para cada tipo pedido y para cada acción. Por nombre, para
# buscarla en el módulo al llamar
CREAR = {
    "desbloqueo_cuenta": "crear_desbloqueo",
    "baja_usuario": "crear_baja",
    "reactivacion_cuenta": "crear_reactivacion",
    "cambio_nivel": "crear_cambio_nivel",
}
EJECUTAR = {
    "desbloquear": "desbloquear_cuenta",
    "desactivar": "desactivar_cuenta",
    "reactivar": "reactivar_cuenta",
    "cambiar_nivel": "cambiar_nivel",
}


class ControladorCuentas:
    def __init__(self, vista: VistaCuentas, id_usuario: int, *, login: str,
                 cuenta_bloqueada: Callable[[], None]) -> None:
        self.vista = vista
        self.id_usuario = id_usuario
        # Login del usuario de la sesión: para volver a pedir su contraseña (RF-059)
        # y para no poner botones en su propia cuenta
        self.login = login
        self.cuenta_bloqueada = cuenta_bloqueada
        vista.abierta.connect(self.cargar)
        vista.actualizar_pedido.connect(self.cargar)
        vista.peticion_pedida.connect(self.pedir)
        vista.ejecucion_pedida.connect(self.ejecutar)

    def cargar(self) -> None:
        try:
            filas = repositorio.cuentas(self.id_usuario)
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.mostrar_cuentas(filas, self.login)

    def pedir(self, tipo: str, login: str, prioridad: str, motivo: str,
              duracion_min: int, nivel: int = 0) -> None:
        """nivel solo cuenta en el cambio de nivel: crear_cambio_nivel lo lleva detrás
        del login."""
        crear = getattr(repositorio, CREAR[tipo])
        nivel_pedido = (nivel,) if tipo == "cambio_nivel" else ()
        try:
            crear(self.id_usuario, login, *nivel_pedido, prioridad, motivo, duracion_min)
        except ErrorRegla as error:
            # Ya pedida o la cuenta cambió mientras la lista estaba abierta
            self.vista.mostrar_error(str(error))
            self.cargar()
            return
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.peticion_enviada()
        self.cargar()

    def ejecutar(self, accion: str, login: str, id_solicitud: int, fase: str,
                 contrasena: str) -> None:
        """Desbloquear, desactivar o reactivar. Con la contraseña correcta: empieza el
        permiso si hace falta y hace la acción. Si la acción falla, el permiso queda
        en ejecución y se puede volver a pulsar."""
        # Antes de la contraseña: una acción que no está en EJECUTAR da KeyError sin
        # que cuente como intento
        hacer = getattr(repositorio, EJECUTAR[accion])
        if not reautenticacion.comprobar(self.login, contrasena, self.vista.mostrar_error,
                                         self.cuenta_bloqueada):
            return
        try:
            if fase == "autorizada":
                repositorio.iniciar_permiso(self.id_usuario, id_solicitud)
            hacer(self.id_usuario, login)
        except ErrorRegla as error:
            self.vista.mostrar_error(str(error))
            self.cargar()
            return
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.accion_hecha(accion)
        self.cargar()
