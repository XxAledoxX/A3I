"""Controlador del botón «Marcar a revisar» de los paneles (RF-048, RF-049)."""

from collections.abc import Callable

from PySide6.QtWidgets import QPushButton, QWidget

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view import revision

MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."
MENSAJE_NINGUNO = "No tienes equipos que se puedan marcar ahora."
MENSAJE_MOTIVO = "El motivo es obligatorio."


class ControladorRevision:
    def __init__(self, panel: QWidget, boton: QPushButton, id_usuario: int,
                 refrescar: Callable[[], None] | None = None) -> None:
        self.panel = panel
        self.id_usuario = id_usuario
        self.refrescar = refrescar
        boton.clicked.connect(self.marcar)

    def marcar(self) -> None:
        try:
            equipos = [e for e in repositorio.equipos_revisables(self.id_usuario)
                       if e["estado"] in revision.MARCABLES]
        except ErrorBaseDatos:
            revision.avisar(self.panel, MENSAJE_SIN_CONEXION, error=True)
            return
        if not equipos:
            revision.avisar(self.panel, MENSAJE_NINGUNO)
            return
        datos = revision.pedir_revision(self.panel, equipos)
        if datos is None:
            return
        dispositivo, motivo = datos
        if not motivo.strip():
            revision.avisar(self.panel, MENSAJE_MOTIVO, error=True)
            return
        try:
            id_solicitud = repositorio.marcar_a_revisar(self.id_usuario, dispositivo,
                                                        motivo.strip())
        except ErrorRegla as error:
            revision.avisar(self.panel, str(error), error=True)
            return
        except ErrorBaseDatos:
            revision.avisar(self.panel, MENSAJE_SIN_CONEXION, error=True)
            return
        revision.avisar(self.panel, f"Equipo marcado a revisar. Se ha creado la solicitud "
                                    f"de revisión n.º {id_solicitud}.")
        if self.refrescar is not None:
            self.refrescar()
