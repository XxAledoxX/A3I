"""Contraseña en las acciones críticas (RF-059): la usan actuadores y Por aprobar."""

from collections.abc import Callable

from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.model import autenticacion
from app.model.autenticacion import Reautenticacion
from app.model.repositorio import ErrorBaseDatos

MENSAJE_INCORRECTA = "Contraseña incorrecta"


def comprobar(login: str, contrasena: str, mostrar_error: Callable[[str], None],
              cuenta_bloqueada: Callable[[], None]) -> bool:
    """True si se puede seguir con la acción; si no, ya ha avisado."""
    try:
        resultado = autenticacion.comprobar_contrasena(login, contrasena)
    except ErrorBaseDatos:
        mostrar_error(MENSAJE_SIN_CONEXION)
        return False
    if resultado is Reautenticacion.BLOQUEADA:
        cuenta_bloqueada()
        return False
    if resultado is Reautenticacion.INCORRECTA:
        mostrar_error(MENSAJE_INCORRECTA)
        return False
    return True
