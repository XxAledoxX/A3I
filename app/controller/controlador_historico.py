"""Controlador del histórico: pide a la BD lo que elige el usuario en la vista."""

from datetime import datetime

from app.model import exportacion, repositorio
from app.model.repositorio import ErrorBaseDatos
from app.view.vista_historico import VistaHistorico

MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."
MENSAJE_NO_GUARDADO = "No se ha podido guardar el archivo."


class ControladorHistorico:
    def __init__(self, vista: VistaHistorico, id_usuario: int) -> None:
        self.vista = vista
        self.id_usuario = id_usuario
        vista.abierta.connect(self.cargar_variables)
        vista.consulta_pedida.connect(self.consultar)
        vista.exportacion_pedida.connect(self.exportar)

    def cargar_variables(self) -> None:
        """Las variables del desplegable son las que el usuario ve en el panel."""
        try:
            lecturas = repositorio.ultimas_lecturas(self.id_usuario)
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.poner_variables(lecturas)

    def consultar(self, variable: str, desde: datetime, hasta: datetime) -> None:
        try:
            filas = repositorio.historico_lecturas(self.id_usuario, variable, desde, hasta)
        except ErrorBaseDatos:
            self.vista.mostrar_error(MENSAJE_SIN_CONEXION)
            return
        self.vista.mostrar_historico(filas)

    def exportar(self, ruta: str) -> None:
        """Guarda en CSV lo que se está viendo en la vista."""
        variable = self.vista.variable_mostrada
        unidad = self.vista.variables.get(variable, {}).get("unidad", "")
        try:
            exportacion.exportar_historico(ruta, variable, unidad, self.vista.filas)
        except OSError:
            self.vista.mostrar_error(MENSAJE_NO_GUARDADO)
            return
        self.vista.mostrar_exportado(ruta)
