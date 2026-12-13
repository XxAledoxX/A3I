"""Ventana principal: cabecera, menú lateral según el perfil y contenido."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.view.dialogo_avisos import DialogoAvisos
from app.view.panel_equipos import PanelEquipos
from app.view.panel_planta import ETIQUETAS_SECTOR, ETIQUETAS_VARIABLE, PanelPlanta
from app.view.panel_seguridad import PanelSeguridad
from app.view.configuracion import TEXTO_CONFIGURAR
from app.view.pantalla import ajustar_a_pantalla
from app.view.revision import poner_boton, poner_boton_revision
from app.view.vista_actuadores import VistaActuadores
from app.view.vista_alarmas_acceso import VistaAlarmasAcceso
from app.view.vista_alertas import VistaAlertas
from app.view.vista_cuentas import VistaCuentas
from app.view.vista_historico import VistaHistorico
from app.view.vista_permisos import VistaPermisos
from app.view.vista_por_aprobar import VistaPorAprobar
from app.view.vista_registro import VistaRegistro
from app.view.vista_solicitudes import VistaSolicitudes

LOGO = Path(__file__).resolve().parent / "estilos" / "logo_icono.png"

MENSAJE_SIN_CONEXION = "Sin conexión · Reintentando…"
SECCION_ALERTAS = "Avisos y alarmas"

# Secciones del menú de cada perfil (sacadas de los mockups)
MENUS = {
    "cientificos": [
        ("Planta", ["Panel de planta", "Histórico", "Actuadores", "Avisos y alarmas"]),
        ("Gestión", ["Mis solicitudes", "Mis permisos activos", "Por aprobar", "Registro"]),
    ],
    "seguridad": [
        ("Instalación", ["Cámaras", "Avisos y alarmas", "Puertas y accesos", "Cronología",
                         "Niveles"]),
        ("Gestión", ["Mis solicitudes", "Mis permisos activos", "Por aprobar", "Registro"]),
    ],
    "tech": [
        ("Equipos y cuentas", ["Dispositivos", "Configuración", "Cuentas"]),
        ("Gestión", ["Solicitudes y permisos", "Por aprobar", "Registro"]),
    ],
}

# Sección del menú donde va el panel de cada perfil
PANELES = {
    "Panel de planta": PanelPlanta,
    "Cámaras": PanelSeguridad,
    "Dispositivos": PanelEquipos,
}

# Texto que se muestra para cada valor de la BD
ETIQUETAS_PERFIL = {
    "cientificos": "Científicos",
    "seguridad": "Seguridad",
    "tech": "Tech/Mantenimiento",
}
ETIQUETAS_RANGO = {
    "empleado": "Empleado",
    "jefe_sector": "Jefe de sector",
    "subjefe_sector": "Subjefe de sector",
    "jefe_perfil": "Jefe de perfil",
    "subjefe_perfil": "Subjefe de perfil",
}

# Niveles solo lo ven los jefes y subjefes de Seguridad
SOLO_JEFES = {"Niveles"}
RANGOS_JEFE = {"jefe_perfil", "subjefe_perfil"}

# Por aprobar solo lo ven quienes pueden aprobar algo (regla N+1, RF-076)
SOLO_APROBADORES = {"Por aprobar"}
RANGOS_APROBADOR = {"jefe_sector", "subjefe_sector", "jefe_perfil", "subjefe_perfil"}


def ve_por_aprobar(rango: str) -> bool:
    """True si el rango puede aprobar solicitudes."""
    return rango in RANGOS_APROBADOR


def secciones_menu(perfil: str, rango: str) -> list[tuple[str, list[str]]]:
    """Devuelve los grupos del menú que puede ver el usuario."""
    grupos = []
    for grupo, opciones in MENUS[perfil]:
        if rango not in RANGOS_JEFE:
            opciones = [o for o in opciones if o not in SOLO_JEFES]
        if not ve_por_aprobar(rango):
            opciones = [o for o in opciones if o not in SOLO_APROBADORES]
        grupos.append((grupo, opciones))
    return grupos


class VentanaPrincipal(QMainWindow):
    """Ventana que se abre tras el login. Emite cerrar_sesion_pedido y marcar_aviso_pedido."""

    cerrar_sesion_pedido = Signal()
    marcar_aviso_pedido = Signal(int)

    def __init__(self, perfil: str, rango: str) -> None:
        super().__init__()
        self.perfil = perfil
        self.setWindowTitle("A3I · Central nuclear")
        ajustar_a_pantalla(self, 1366, 768)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._cabecera())

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(0)
        # El controlador le pasa las lecturas al panel del perfil
        self.panel: PanelPlanta | PanelSeguridad | PanelEquipos | None = None
        # «Marcar a revisar» en el título del panel (RF-048)
        self.boton_revision: QPushButton | None = None
        # «Configurar equipo» en el panel de Tech (RF-091)
        self.boton_configurar: QPushButton | None = None
        self.historico: VistaHistorico | None = None
        self.actuadores: VistaActuadores | None = None
        self.solicitudes: VistaSolicitudes | None = None
        self.por_aprobar: VistaPorAprobar | None = None
        self.permisos: VistaPermisos | None = None
        self.alertas: VistaAlertas | None = None
        self.registro: VistaRegistro | None = None
        self.alarmas_acceso: VistaAlarmasAcceso | None = None
        self.cuentas: VistaCuentas | None = None
        self.paginas = QStackedWidget()
        cuerpo.addWidget(self._menu(secciones_menu(perfil, rango)))
        # En pantallas pequeñas la sección se desplaza en vez de agrandar la ventana (RF-019)
        self.desplazable = QScrollArea()
        self.desplazable.setProperty("tipo", "panel")
        self.desplazable.setWidgetResizable(True)
        self.desplazable.setWidget(self.paginas)
        cuerpo.addWidget(self.desplazable, 1)
        layout.addLayout(cuerpo, 1)
        self.setCentralWidget(central)
        self._politicas: dict[QWidget, QSizePolicy] = {}
        self.paginas.currentChanged.connect(self._solo_cuenta_la_visible)
        self._solo_cuenta_la_visible(self.paginas.currentIndex())

    def _solo_cuenta_la_visible(self, indice: int) -> None:
        """Las secciones ocultas no cuentan para el tamaño mínimo."""
        for i in range(self.paginas.count()):
            pagina = self.paginas.widget(i)
            self._politicas.setdefault(pagina, pagina.sizePolicy())
            if i == indice:
                pagina.setSizePolicy(self._politicas[pagina])
            else:
                pagina.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.paginas.updateGeometry()

    def _cabecera(self) -> QFrame:
        cabecera = QFrame()
        cabecera.setProperty("zona", "oscura")
        layout = QHBoxLayout(cabecera)
        layout.setContentsMargins(24, 12, 24, 12)

        logo = QLabel()
        logo.setPixmap(QPixmap(str(LOGO)).scaled(
            36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        titulo = QLabel("Central nuclear · Dashboard")
        titulo.setProperty("tipo", "etiqueta")
        layout.addWidget(logo)
        layout.addSpacing(8)
        layout.addWidget(titulo)
        layout.addStretch()

        # Fuego ahora mismo, para todos los perfiles (RF-042)
        self.aviso_fuego = QPushButton()
        self.aviso_fuego.setProperty("tipo", "peligro")
        self.aviso_fuego.setToolTip("Ver el detector de llama")
        self.aviso_fuego.clicked.connect(self.ir_a_fuego)
        self.aviso_fuego.hide()
        layout.addWidget(self.aviso_fuego)
        layout.addSpacing(12)

        # Aviso de alarma activa, se vea la pantalla que se vea (RNF-11)
        self.aviso_alarma = QPushButton()
        self.aviso_alarma.setProperty("tipo", "peligro")
        self.aviso_alarma.setToolTip("Ver avisos y alarmas")
        self.aviso_alarma.clicked.connect(self.ir_a_alertas)
        self.aviso_alarma.hide()
        layout.addWidget(self.aviso_alarma)
        layout.addSpacing(12)

        # Cuentas bloqueadas, solo para quien recibe los avisos (RF-006)
        self.avisos_cuentas: list[dict] = []
        self.aviso_cuentas = QPushButton()
        self.aviso_cuentas.setProperty("tipo", "secundario")
        self.aviso_cuentas.setToolTip("Ver los avisos")
        self.aviso_cuentas.clicked.connect(self.abrir_avisos)
        self.aviso_cuentas.hide()
        layout.addWidget(self.aviso_cuentas)
        layout.addSpacing(12)

        # Aviso de pérdida de conexión, oculto mientras llegan datos
        self.aviso_conexion = QLabel(MENSAJE_SIN_CONEXION)
        self.aviso_conexion.setProperty("estado", "alarma")
        self.aviso_conexion.hide()
        layout.addWidget(self.aviso_conexion)
        layout.addSpacing(12)

        # Datos del usuario (los rellena RF-008)
        self.caja_usuario = QFrame()
        self.caja_usuario.setProperty("tipo", "caja_usuario")
        datos = QVBoxLayout(self.caja_usuario)
        datos.setContentsMargins(12, 6, 12, 6)
        datos.setSpacing(2)
        self.nombre_usuario = QLabel()
        self.nombre_usuario.setProperty("tipo", "dato")
        self.detalle_usuario = QLabel()
        datos.addWidget(self.nombre_usuario)
        datos.addWidget(self.detalle_usuario)
        layout.addWidget(self.caja_usuario)
        layout.addSpacing(12)

        self.boton_cerrar = QPushButton("Cerrar sesión")
        self.boton_cerrar.setProperty("tipo", "secundario")
        self.boton_cerrar.clicked.connect(self.cerrar_sesion_pedido)
        layout.addWidget(self.boton_cerrar)
        return cabecera

    def mostrar_sin_conexion(self, visible: bool) -> None:
        """Muestra u oculta el aviso de «Sin conexión»."""
        self.aviso_conexion.setVisible(visible)

    def mostrar_alarmas(self, variables: list[str]) -> None:
        """Enseña las variables con alarma activa, u oculta el aviso si no hay."""
        nombres = [ETIQUETAS_VARIABLE.get(v, v) for v in variables]
        self.aviso_alarma.setText("Alarma: " + ", ".join(nombres))
        self.aviso_alarma.setVisible(bool(variables))

    def mostrar_fuego(self, sectores: list[str]) -> None:
        """Enseña los sectores con fuego, u oculta el aviso si no hay."""
        nombres = [ETIQUETAS_SECTOR.get(s, s) for s in sectores]
        self.aviso_fuego.setText("Fuego · " + ", ".join(nombres))
        self.aviso_fuego.setVisible(bool(sectores))

    def ir_a_fuego(self) -> None:
        """A «Avisos y alarmas»; Tech, que no la tiene, a su panel con la llama."""
        textos = [boton.text() for boton in self.botones_menu.buttons()]
        destino = SECCION_ALERTAS if SECCION_ALERTAS in textos else next(
            (texto for texto in textos if texto in PANELES), None)
        for boton in self.botones_menu.buttons():
            if boton.text() == destino:
                boton.click()

    def mostrar_avisos(self, avisos: list[dict]) -> None:
        """Enseña cuántos avisos hay sin leer, u oculta el botón."""
        self.avisos_cuentas = avisos
        # Si todos son de cuentas, se dice así; con avisos de la llama (RF-043), «avisos»
        if all(a["tipo"] == "bloqueo_cuenta" for a in avisos):
            texto = "cuenta bloqueada" if len(avisos) == 1 else "cuentas bloqueadas"
        else:
            texto = "aviso" if len(avisos) == 1 else "avisos"
        self.aviso_cuentas.setText(f"{len(avisos)} {texto}")
        self.aviso_cuentas.setVisible(bool(avisos))

    def abrir_avisos(self) -> None:
        dialogo = DialogoAvisos(self, self.avisos_cuentas)
        dialogo.marcar_pedido.connect(self.marcar_aviso_pedido)
        dialogo.exec()

    def ir_a_alertas(self) -> None:
        for boton in self.botones_menu.buttons():
            if boton.text() == SECCION_ALERTAS:
                boton.click()

    def mostrar_usuario(self, nombre: str, perfil: str, nivel: int, rango: str) -> None:
        """Rellena la cabecera con los datos del usuario."""
        self.nombre_usuario.setText(nombre)
        self.detalle_usuario.setText(
            f"{ETIQUETAS_PERFIL[perfil]} · Nivel {nivel} · {ETIQUETAS_RANGO[rango]}"
        )

    def _menu(self, grupos: list[tuple[str, list[str]]]) -> QFrame:
        menu = QFrame()
        menu.setProperty("zona", "oscura")
        menu.setFixedWidth(232)
        layout = QVBoxLayout(menu)
        layout.setContentsMargins(12, 24, 12, 24)
        layout.setSpacing(4)

        self.botones_menu = QButtonGroup(self)
        for grupo, opciones in grupos:
            seccion = QLabel(grupo.upper())
            seccion.setProperty("tipo", "seccion")
            layout.addSpacing(12)
            layout.addWidget(seccion)
            for opcion in opciones:
                boton = QPushButton(opcion)
                boton.setProperty("tipo", "menu")
                boton.setCheckable(True)
                indice = self.paginas.addWidget(self._pagina(opcion))
                self.botones_menu.addButton(boton, indice)
                layout.addWidget(boton)
        layout.addStretch()

        self.botones_menu.idClicked.connect(self.paginas.setCurrentIndex)
        self.botones_menu.button(0).setChecked(True)
        return menu

    def _pagina(self, titulo: str) -> QWidget:
        if titulo in PANELES:
            self.panel = PANELES[titulo](titulo)
            self.boton_revision = poner_boton_revision(self.panel)
            if isinstance(self.panel, PanelEquipos):
                self.boton_configurar = poner_boton(self.panel, TEXTO_CONFIGURAR)
            return self.panel
        if titulo == "Histórico":
            self.historico = VistaHistorico(titulo)
            return self.historico
        if titulo == "Actuadores":
            self.actuadores = VistaActuadores(titulo)
            return self.actuadores
        if titulo == "Mis solicitudes":
            self.solicitudes = VistaSolicitudes(titulo, self.perfil)
            return self.solicitudes
        if titulo == "Mis permisos activos":
            self.permisos = VistaPermisos(titulo)
            return self.permisos
        if titulo == "Solicitudes y permisos":
            # Tech: las dos vistas en pestañas; cada una se recarga al mostrarse
            self.solicitudes = VistaSolicitudes("Mis solicitudes", self.perfil)
            self.permisos = VistaPermisos("Mis permisos activos")
            pestanas = QTabWidget()
            pestanas.addTab(self.solicitudes, "Mis solicitudes")
            pestanas.addTab(self.permisos, "Mis permisos activos")
            return pestanas
        if titulo == "Por aprobar":
            self.por_aprobar = VistaPorAprobar(titulo)
            return self.por_aprobar
        if titulo == SECCION_ALERTAS:
            self.alertas = VistaAlertas(titulo)
            return self.alertas
        if titulo == "Registro":
            self.registro = VistaRegistro(titulo)
            return self.registro
        if titulo == "Puertas y accesos":
            self.alarmas_acceso = VistaAlarmasAcceso(titulo)
            return self.alarmas_acceso
        if titulo == "Cuentas":
            self.cuentas = VistaCuentas(titulo)
            return self.cuentas

        # El resto de secciones, de momento, son páginas vacías
        pagina = QWidget()
        layout = QVBoxLayout(pagina)
        layout.setContentsMargins(32, 28, 32, 28)
        etiqueta = QLabel(titulo)
        etiqueta.setProperty("tipo", "titulo")
        aviso = QLabel("Esta vista llegará en los próximos sprints.")
        aviso.setProperty("tipo", "subtitulo")
        layout.addWidget(etiqueta)
        layout.addWidget(aviso)
        layout.addStretch()
        return pagina
