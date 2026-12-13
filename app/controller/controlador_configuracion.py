"""Controlador del botón «Configurar equipo» de Tech (RF-091)."""

from PySide6.QtWidgets import QPushButton, QWidget

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view import configuracion
from app.view.revision import avisar

MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."
MENSAJE_SIN_PERMISO = ("No tienes ningún permiso de cambio en marcha. Pide una solicitud "
                       "«Cambio en un equipo» y empiézala en «Mis permisos activos».")
MENSAJE_RANGO = "El mínimo tiene que ser menor que el máximo."
MENSAJE_BANDAS = "La banda normal no puede acabar después de la restringida."
MENSAJE_HECHO = "Cambio guardado. El permiso ya se ha usado."


def comprobar(fila: dict, valores: dict) -> str | None:
    """Lo que se puede comprobar antes de ir a la BD (RF-015)."""
    if fila["variable"] is not None:
        return MENSAJE_RANGO if valores["minimo"] >= valores["maximo"] else None
    if valores["max_normal"] > valores["max_restringida"]:
        return MENSAJE_BANDAS
    return None


class ControladorConfiguracion:
    def __init__(self, panel: QWidget, boton: QPushButton, id_usuario: int) -> None:
        self.panel = panel
        self.id_usuario = id_usuario
        boton.clicked.connect(self.configurar)

    def configurar(self) -> None:
        try:
            filas = repositorio.equipos_configurables(self.id_usuario)
        except ErrorBaseDatos:
            avisar(self.panel, MENSAJE_SIN_CONEXION, error=True)
            return
        if not filas:
            avisar(self.panel, MENSAJE_SIN_PERMISO)
            return
        datos = configuracion.pedir_configuracion(self.panel, filas)
        if datos is None:
            return
        fila, valores = datos
        error = comprobar(fila, valores)
        if error:
            avisar(self.panel, error, error=True)
            return
        try:
            if fila["variable"] is not None:
                repositorio.configurar_variable(self.id_usuario, fila["variable"],
                                                valores["minimo"], valores["maximo"])
            else:
                repositorio.configurar_actuador(self.id_usuario, fila["dispositivo"],
                                                valores["max_normal"],
                                                valores["max_restringida"],
                                                valores["velocidad"])
        except ErrorRegla as error:
            avisar(self.panel, str(error), error=True)
            return
        except ErrorBaseDatos:
            avisar(self.panel, MENSAJE_SIN_CONEXION, error=True)
            return
        avisar(self.panel, MENSAJE_HECHO)
