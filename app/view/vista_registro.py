"""Registro de auditoría: lo que el perfil puede ver, con filtros (RF-089). Solo lectura."""

from datetime import datetime, time

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

# Las de ventana_principal no se importan: ventana_principal importa esta vista
ETIQUETAS_PERFIL = {"cientificos": "Científicos", "seguridad": "Seguridad",
                    "tech": "Tech/Mantenimiento"}

# Texto de cada acción que apuntan los triggers del 025 y la consulta del 026
ETIQUETAS_ACCION = {
    "fijar_consigna": "Consigna de un actuador",
    "abrir_barrera": "Abrir la barrera",
    "cerrar_barrera": "Cerrar la barrera",
    "mover_camara": "Mover la cámara",
    "cambiar_estado_dispositivo": "Estado de un dispositivo",
    "asignar_alerta": "Asignar una alerta",
    "terminar_alerta": "Terminar una alerta",
    "devolver_alerta": "Devolver una alerta",
    "resolver_alerta": "Resolver una alerta",
    "crear_solicitud": "Crear una solicitud",
    "cancelar_solicitud": "Cancelar una solicitud",
    "aprobar_solicitud": "Aprobar una solicitud",
    "rechazar_solicitud": "Rechazar una solicitud",
    "caducar_permiso": "Caducar un permiso",
    "iniciar_permiso": "Iniciar un permiso",
    "cerrar_permiso": "Cerrar un permiso",
    "login_fallido": "Inicio de sesión fallido",
    "bloquear_cuenta": "Bloquear una cuenta",
    "activar_cuenta": "Activar una cuenta",
    "desactivar_cuenta": "Desactivar una cuenta",
    "cambiar_nivel": "Cambio de nivel o rango",
    "consultar_registro": "Consultar el registro",
    "alarma_acceso": "Alarma de acceso",
    "atender_alarma_acceso": "Atender una alarma de acceso",
}
COLUMNAS = ["Fecha y hora", "Usuario", "Perfil", "Acción", "Detalle"]
DIAS_POR_DEFECTO = 7

MENSAJE_FECHAS = "La fecha de inicio tiene que ser anterior a la de fin."
MENSAJE_VACIO = "No hay acciones con esos filtros."
MENSAJE_LIMITE = "Se muestran las 500 acciones más recientes; afina los filtros para ver otras."
LIMITE = 500


def texto_accion(accion: str) -> str:
    return ETIQUETAS_ACCION.get(accion, accion)


def _celda(texto: str) -> QTableWidgetItem:
    celda = QTableWidgetItem(texto)
    celda.setFlags(celda.flags() & ~Qt.ItemIsEditable)
    return celda


class VistaRegistro(QWidget):
    """Emite consulta_pedida(login, accion, desde, hasta); login y accion pueden ser None."""

    consulta_pedida = Signal(object, object, object, object)

    def __init__(self, titulo: str) -> None:
        super().__init__()
        self.consultada = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(12)

        etiqueta = QLabel(titulo)
        etiqueta.setProperty("tipo", "titulo")
        subtitulo = QLabel("Acciones de tu ámbito. Cada consulta también queda registrada.")
        subtitulo.setProperty("tipo", "subtitulo")
        layout.addWidget(etiqueta)
        layout.addWidget(subtitulo)

        self.usuario = QLineEdit()
        self.usuario.setPlaceholderText("Todos")
        self.usuario.setMaximumWidth(160)
        self.usuario.returnPressed.connect(self.pedir_consulta)
        self.accion = QComboBox()
        self.accion.addItem("Todas", None)
        for clave, texto in sorted(ETIQUETAS_ACCION.items(), key=lambda par: par[1]):
            self.accion.addItem(texto, clave)
        hoy = QDate.currentDate()
        self.desde = QDateEdit(hoy.addDays(-DIAS_POR_DEFECTO))
        self.hasta = QDateEdit(hoy)
        for fecha in (self.desde, self.hasta):
            fecha.setCalendarPopup(True)
            fecha.setDisplayFormat("dd/MM/yyyy")
        self.boton_buscar = QPushButton("Buscar")
        self.boton_buscar.setProperty("tipo", "primario")
        self.boton_buscar.clicked.connect(self.pedir_consulta)

        filtros = QHBoxLayout()
        for texto, campo in (("Usuario", self.usuario), ("Acción", self.accion),
                             ("Desde", self.desde), ("Hasta", self.hasta)):
            filtros.addWidget(QLabel(texto))
            filtros.addWidget(campo)
            filtros.addSpacing(8)
        filtros.addStretch()
        filtros.addWidget(self.boton_buscar)
        layout.addLayout(filtros)

        self.mensaje = QLabel()
        self.mensaje.setProperty("tipo", "nota")
        self.mensaje.hide()
        layout.addWidget(self.mensaje)

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.verticalHeader().hide()
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(QHeaderView.ResizeToContents)
        cabecera.setStretchLastSection(True)
        layout.addWidget(self.tabla, 1)

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        # Solo la primera vez: cada consulta deja una fila en el registro
        if not self.consultada:
            self.consultada = True
            self.pedir_consulta()

    def pedir_consulta(self) -> None:
        desde = datetime.combine(self.desde.date().toPython(), time.min)
        hasta = datetime.combine(self.hasta.date().toPython(), time.max.replace(microsecond=0))
        if desde > hasta:
            self.mostrar_error(MENSAJE_FECHAS)
            return
        login = self.usuario.text().strip() or None
        self.consulta_pedida.emit(login, self.accion.currentData(), desde, hasta)

    def mostrar_error(self, texto: str) -> None:
        self.mensaje.setProperty("tipo", "error")
        self.mensaje.style().polish(self.mensaje)
        self.mensaje.setText(texto)
        self.mensaje.show()

    def mostrar_registro(self, filas: list[dict]) -> None:
        self.tabla.setRowCount(len(filas))
        for i, fila in enumerate(filas):
            perfil = ETIQUETAS_PERFIL.get(fila["perfil"], "—")
            valores = [fila["fecha"].strftime("%d/%m/%Y %H:%M:%S"), fila["login"] or "—",
                       perfil, texto_accion(fila["accion"]), fila["detalle"] or ""]
            for j, valor in enumerate(valores):
                self.tabla.setItem(i, j, _celda(valor))
        self.mensaje.setProperty("tipo", "nota")
        self.mensaje.style().polish(self.mensaje)
        if not filas:
            self.mensaje.setText(MENSAJE_VACIO)
        elif len(filas) >= LIMITE:
            self.mensaje.setText(MENSAJE_LIMITE)
        self.mensaje.setVisible(not filas or len(filas) >= LIMITE)
