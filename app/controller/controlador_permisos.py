"""Controlador de Mis permisos activos: lista, inicia y cierra permisos."""

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_permisos import VistaPermisos

MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."


class ControladorPermisos:
    def __init__(self, vista: VistaPermisos, id_usuario: int) -> None:
        self.vista = vista
        self.id_usuario = id_usuario
        vista.abierta.connect(self.cargar)
        vista.actualizar_pedido.connect(self.cargar)
        vista.inicio_pedido.connect(self.iniciar)
        vista.cierre_pedido.connect(self.cerrar)

    def cargar(self) -> None:
        try:
            filas = repositorio.mis_permisos_activos(self.id_usuario)
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.mostrar_permisos(filas)

    def iniciar(self, id_solicitud: int) -> None:
        try:
            repositorio.iniciar_permiso(self.id_usuario, id_solicitud)
        except ErrorRegla as error:
            # Puede haber caducado mientras la lista estaba abierta
            self.vista.mostrar_error(str(error))
            self.cargar()
            return
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.permiso_iniciado()
        self.cargar()

    def cerrar(self, id_solicitud: int, justificacion: str) -> None:
        try:
            repositorio.cerrar_permiso(self.id_usuario, id_solicitud, justificacion)
        except ErrorRegla as error:
            self.vista.mostrar_error(str(error))
            self.cargar()
            return
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.permiso_cerrado()
        self.cargar()
