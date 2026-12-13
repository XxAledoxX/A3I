"""Controlador del login: une la ventana de login con la autenticación."""

from functools import partial

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication

from app import config
from app.controller.controlador_actuadores import ControladorActuadores
from app.controller.controlador_alarmas_acceso import ControladorAlarmasAcceso
from app.controller.controlador_alertas import ControladorAlertas
from app.controller.controlador_avisos import ControladorAvisos
from app.controller.controlador_cuentas import ControladorCuentas
from app.controller.controlador_fuego import ControladorFuego
from app.controller.controlador_historico import ControladorHistorico
from app.controller.controlador_llama import ControladorLlama
from app.controller.controlador_configuracion import ControladorConfiguracion
from app.controller.controlador_revision import ControladorRevision
from app.controller.controlador_panel import ControladorPanel
from app.controller.controlador_permisos import ControladorPermisos
from app.controller.controlador_por_aprobar import ControladorPorAprobar
from app.controller.controlador_registro import ControladorRegistro
from app.controller.controlador_seguridad import ControladorSeguridad
from app.controller.controlador_solicitudes import ControladorSolicitudes
from app.model import autenticacion, repositorio
from app.model.repositorio import ErrorBaseDatos
from app.model.usuario import Usuario
from app.view.ventana_login import VentanaLogin
from app.view.panel_seguridad import PanelSeguridad
from app.view.ventana_principal import VentanaPrincipal

# Mismo mensaje sea cual sea el fallo, para no dar pistas
MENSAJE_ERROR = "Usuario o contraseña incorrectos."
MENSAJE_SIN_CONEXION = "No se ha podido conectar. Inténtalo más tarde."
MENSAJE_INACTIVIDAD = "La sesión se ha cerrado por inactividad."
MENSAJE_BLOQUEADA = "Tu cuenta se ha bloqueado por demasiados intentos fallidos."

# Reciben los avisos de cuentas bloqueadas (RF-006, trigger del 012)
RANGOS_AVISOS = {"jefe_perfil", "subjefe_perfil"}

# Eventos que cuentan como que el usuario sigue usando la aplicación
EVENTOS_ACTIVIDAD = {QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.Wheel}


class DetectorActividad(QObject):
    """Reinicia el temporizador cada vez que el usuario pulsa algo."""

    def __init__(self, temporizador: QTimer) -> None:
        super().__init__()
        self.temporizador = temporizador

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if evento.type() in EVENTOS_ACTIVIDAD:
            self.temporizador.start()
        return False


class ControladorLogin:
    def __init__(self) -> None:
        self.ventana_login = VentanaLogin()
        self.ventana_principal: VentanaPrincipal | None = None
        self.controlador_panel: ControladorPanel | None = None
        self.controlador_historico: ControladorHistorico | None = None
        self.controlador_solicitudes: ControladorSolicitudes | None = None
        self.controlador_por_aprobar: ControladorPorAprobar | None = None
        self.controlador_permisos: ControladorPermisos | None = None
        self.controlador_alertas: ControladorAlertas | None = None
        self.controlador_actuadores: ControladorActuadores | None = None
        self.controlador_seguridad: ControladorSeguridad | None = None
        self.controlador_registro: ControladorRegistro | None = None
        self.controlador_avisos: ControladorAvisos | None = None
        self.controlador_alarmas_acceso: ControladorAlarmasAcceso | None = None
        self.controlador_llama: ControladorLlama | None = None
        self.controlador_revision: ControladorRevision | None = None
        self.controlador_configuracion: ControladorConfiguracion | None = None
        self.controlador_fuego: ControladorFuego | None = None
        self.controlador_cuentas: ControladorCuentas | None = None
        self.ventana_login.login_pedido.connect(self.iniciar_sesion)

        self.temporizador = QTimer()
        self.temporizador.setSingleShot(True)
        self.temporizador.timeout.connect(self.sesion_caducada)
        self.detector = DetectorActividad(self.temporizador)

    def mostrar(self) -> None:
        self.ventana_login.show()

    def iniciar_sesion(self, login: str, contrasena: str) -> None:
        try:
            usuario = autenticacion.autenticar(login, contrasena)
        except ErrorBaseDatos:
            self.ventana_login.mostrar_error(MENSAJE_SIN_CONEXION)
            return

        if usuario is None:
            self.ventana_login.mostrar_error(MENSAJE_ERROR)
            return
        self.abrir_ventana_principal(usuario)

    def abrir_ventana_principal(self, usuario: Usuario) -> None:
        """Abre la ventana con el menú del perfil del usuario."""
        self.ventana_principal = VentanaPrincipal(usuario.perfil, usuario.rango)
        self.ventana_principal.mostrar_usuario(
            usuario.nombre, usuario.perfil, usuario.nivel, usuario.rango
        )
        self.ventana_principal.cerrar_sesion_pedido.connect(self.cerrar_sesion)
        self.ventana_principal.show()
        self.ventana_login.limpiar()
        self.ventana_login.close()

        self.temporizador.setInterval(int(config.MINUTOS_INACTIVIDAD * 60 * 1000))
        self.temporizador.start()
        QApplication.instance().installEventFilter(self.detector)
        self.iniciar_refresco(usuario)
        if self.ventana_principal.historico is not None:
            self.controlador_historico = ControladorHistorico(
                self.ventana_principal.historico, usuario.id_usuario
            )
        if self.ventana_principal.solicitudes is not None:
            self.controlador_solicitudes = ControladorSolicitudes(
                self.ventana_principal.solicitudes, usuario.id_usuario
            )
        if self.ventana_principal.permisos is not None:
            self.controlador_permisos = ControladorPermisos(
                self.ventana_principal.permisos, usuario.id_usuario
            )
        if self.ventana_principal.actuadores is not None:
            self.controlador_actuadores = ControladorActuadores(
                self.ventana_principal.actuadores, usuario.id_usuario,
                self.controlador_panel.refrescar if self.controlador_panel else None,
                login=usuario.login, cuenta_bloqueada=self.cuenta_bloqueada,
            )
        if self.ventana_principal.por_aprobar is not None:
            self.controlador_por_aprobar = ControladorPorAprobar(
                self.ventana_principal.por_aprobar, usuario.id_usuario,
                login=usuario.login, cuenta_bloqueada=self.cuenta_bloqueada,
            )
        if self.ventana_principal.cuentas is not None:
            self.controlador_cuentas = ControladorCuentas(
                self.ventana_principal.cuentas, usuario.id_usuario,
                login=usuario.login, cuenta_bloqueada=self.cuenta_bloqueada,
            )
        if self.ventana_principal.registro is not None:
            self.controlador_registro = ControladorRegistro(
                self.ventana_principal.registro, usuario.id_usuario
            )
        if self.ventana_principal.alertas is not None:
            self.controlador_alertas = ControladorAlertas(
                self.ventana_principal.alertas, usuario.id_usuario
            )
            self._avisar_sin_conexion(self.controlador_alertas)
            self.controlador_alertas.alarmas_activas.connect(
                self.ventana_principal.mostrar_alarmas
            )
            self.controlador_alertas.iniciar()
        self.iniciar_avisos(usuario)
        self.iniciar_alarmas_acceso(usuario)
        self.iniciar_fuego(usuario)
        self.iniciar_llama(usuario)
        self.iniciar_revision(usuario)
        self.iniciar_configuracion(usuario)

    def iniciar_alarmas_acceso(self, usuario: Usuario) -> None:
        """Alarmas de acceso de «Puertas y accesos», solo Seguridad (RF-071)."""
        ventana = self.ventana_principal
        if ventana.alarmas_acceso is None:
            return
        self.controlador_alarmas_acceso = ControladorAlarmasAcceso(
            ventana.alarmas_acceso, usuario.id_usuario
        )
        self._avisar_sin_conexion(self.controlador_alarmas_acceso)
        self.controlador_alarmas_acceso.iniciar()

    def iniciar_avisos(self, usuario: Usuario) -> None:
        """Avisos de cuentas bloqueadas en la cabecera, solo para jefes y subjefes de perfil."""
        if usuario.rango not in RANGOS_AVISOS:
            return
        ventana = self.ventana_principal
        self.controlador_avisos = ControladorAvisos(ventana, usuario.id_usuario)
        self.controlador_avisos.avisos.connect(ventana.mostrar_avisos)
        ventana.marcar_aviso_pedido.connect(self.controlador_avisos.marcar_leido)
        self._avisar_sin_conexion(self.controlador_avisos)
        self.controlador_avisos.iniciar()

    def iniciar_llama(self, usuario: Usuario) -> None:
        """Botones del detector de llama en el panel de Tech (RF-043)."""
        panel = self.ventana_principal.panel
        if not hasattr(panel, "cambio_llama_pedido"):
            return
        refrescar = self.controlador_panel.refrescar if self.controlador_panel else None
        self.controlador_llama = ControladorLlama(panel, usuario.id_usuario, refrescar)

    def iniciar_configuracion(self, usuario: Usuario) -> None:
        """Botón «Configurar equipo» del panel de Tech (RF-091)."""
        ventana = self.ventana_principal
        if ventana.boton_configurar is None:
            return
        self.controlador_configuracion = ControladorConfiguracion(
            ventana.panel, ventana.boton_configurar, usuario.id_usuario)

    def iniciar_revision(self, usuario: Usuario) -> None:
        """Botón «Marcar a revisar» del panel (RF-048)."""
        ventana = self.ventana_principal
        if ventana.boton_revision is None:
            return
        refrescar = self.controlador_panel.refrescar if self.controlador_panel else None
        self.controlador_revision = ControladorRevision(
            ventana.panel, ventana.boton_revision, usuario.id_usuario, refrescar)

    def iniciar_fuego(self, usuario: Usuario) -> None:
        """Aviso de fuego en la cabecera para los tres perfiles (RF-042)."""
        ventana = self.ventana_principal
        self.controlador_fuego = ControladorFuego(ventana, usuario.id_usuario)
        self.controlador_fuego.sectores_con_fuego.connect(ventana.mostrar_fuego)
        self._avisar_sin_conexion(self.controlador_fuego)
        self.controlador_fuego.iniciar()

    def iniciar_refresco(self, usuario: Usuario) -> None:
        """Pide los datos del panel cada pocos segundos (RF-017) con su usuario."""
        ventana = self.ventana_principal
        if ventana.panel is None:
            return
        vistas_actuadores = [ventana.actuadores] if ventana.actuadores is not None else []
        self.controlador_panel = ControladorPanel(
            ventana.panel, partial(repositorio.datos_panel, usuario.id_usuario),
            vistas_actuadores,
        )
        self._avisar_sin_conexion(self.controlador_panel)
        if ventana.actuadores is not None:
            self.controlador_panel.error_conexion.connect(ventana.actuadores.sin_conexion)
        self.controlador_panel.iniciar()
        self.iniciar_seguridad(usuario)

    def iniciar_seguridad(self, usuario: Usuario) -> None:
        """Barrera y cámara del panel de Seguridad (RF-065, RF-069)."""
        ventana = self.ventana_principal
        if not isinstance(ventana.panel, PanelSeguridad):
            return
        self.controlador_seguridad = ControladorSeguridad(
            ventana.panel, usuario.id_usuario, self.controlador_panel.refrescar
        )

    def _avisar_sin_conexion(self, controlador: ControladorPanel) -> None:
        """Enseña u oculta el aviso de «Sin conexión» de la cabecera (RF-018)."""
        ventana = self.ventana_principal
        controlador.error_conexion.connect(partial(ventana.mostrar_sin_conexion, True))
        controlador.datos_recibidos.connect(partial(ventana.mostrar_sin_conexion, False))

    def _terminar_sesion(self) -> None:
        """Para el temporizador y el hilo del refresco y cierra la sesión."""
        self.temporizador.stop()
        QApplication.instance().removeEventFilter(self.detector)
        if self.controlador_panel is not None:
            self.controlador_panel.parar()
            self.controlador_panel = None
        self.controlador_historico = None
        self.controlador_solicitudes = None
        self.controlador_por_aprobar = None
        self.controlador_permisos = None
        self.controlador_actuadores = None
        self.controlador_llama = None
        self.controlador_revision = None
        self.controlador_configuracion = None
        self.controlador_seguridad = None
        self.controlador_registro = None
        self.controlador_cuentas = None
        if self.controlador_alertas is not None:
            self.controlador_alertas.parar()
            self.controlador_alertas = None
        if self.controlador_avisos is not None:
            self.controlador_avisos.parar()
            self.controlador_avisos = None
        if self.controlador_alarmas_acceso is not None:
            self.controlador_alarmas_acceso.parar()
            self.controlador_alarmas_acceso = None
        if self.controlador_fuego is not None:
            self.controlador_fuego.parar()
            self.controlador_fuego = None
        autenticacion.cerrar_sesion()

    def cerrar_sesion(self) -> None:
        """Cierra la ventana principal y vuelve al login."""
        self._terminar_sesion()
        self.ventana_login.limpiar()
        self.ventana_login.show()
        self.ventana_principal.close()
        self.ventana_principal.deleteLater()
        self.ventana_principal = None

    def salir(self) -> None:
        """Al cerrar la app (también con la X): si el hilo sigue vivo, Qt aborta."""
        self._terminar_sesion()

    def sesion_caducada(self) -> None:
        self.cerrar_sesion()
        self.ventana_login.mostrar_error(MENSAJE_INACTIVIDAD)

    def cuenta_bloqueada(self) -> None:
        """Al bloquearse con la contraseña de una acción crítica (RF-059)."""
        self.cerrar_sesion()
        self.ventana_login.mostrar_error(MENSAJE_BLOQUEADA)
