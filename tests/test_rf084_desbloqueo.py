"""RF-084: Tech pide el desbloqueo de una cuenta, lo aprueba el jefe o subjefe de perfil
de la cuenta y el mismo Tech desbloquea con un permiso de un solo uso (RF-085).

Las de BD van en una transacción que se deshace, salvo la solicitud y la aprobación,
que se confirman (como en test_rf091). Al acabar, cada solicitud confirmada se cancela
o se cierra con la conexión real, para poder pasar la batería otra vez sin reset.
El desbloqueo no se confirma: tech_bloqueado sigue bloqueado para el resto de pruebas.
Las de pantalla y controlador no usan BD.

    python -m unittest -v tests.test_rf084_desbloqueo
"""

import os
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

from app import config
from app.controller import controlador_cuentas
from app.controller.controlador_cuentas import ControladorCuentas
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.dialogo_avisos import DialogoAvisos
from app.view.vista_cuentas import estado_fila
from app.view.vista_solicitudes import texto_dispositivo
from tests.bd import (
    CUENTA_BLOQUEADA, CUENTA_DESACTIVADA, LOGINS_PRUEBA, PruebaConTransaccion, hay_bd,
)

app = QApplication.instance() or QApplication([])

BLOQUEADA = CUENTA_BLOQUEADA[0]
DESACTIVADA = CUENTA_DESACTIVADA[0]
DURACION_MIN = 30

NO_BLOQUEADA = "La cuenta no está bloqueada"
NO_VALIDA = "Cuenta no válida"
YA_PEDIDO = "Ya has pedido el desbloqueo de esta cuenta"
SIN_MOTIVO = "El motivo es obligatorio"
SIN_PERMISO = "No tienes un permiso para desbloquear esta cuenta"
SIN_AUTORIDAD = "No tienes autoridad para decidir esta solicitud"
LA_PROPIA = "No puedes decidir sobre tu propia solicitud"
JUSTIFICACION = f"{BLOQUEADA}: bloqueado -> activo"
COLUMNAS = {"login", "nombre", "perfil", "sector", "estado_cuenta", "id_solicitud", "tipo",
            "estado", "fase", "nivel_pedido", "nivel"}
TEXTO_AVISO = ("Estas cuentas se han bloqueado por demasiados intentos fallidos. "
               "Para desbloquear una, Tech pide el desbloqueo y lo aprueba "
               "el jefe o subjefe de perfil de esa cuenta.")


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        # Va antes del super: se ejecuta después de deshacer la transacción
        self.addCleanup(self._limpiar_solicitudes)
        self.solicitudes = []
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}

    def _como(self, login: str, funcion, *argumentos):
        cuenta = self.cuentas[login]
        with mock.patch.object(repositorio, "_perfil_conectado", cuenta["perfil"]):
            return funcion(cuenta["id_usuario"], *argumentos)

    def _confirmar(self, login: str) -> None:
        usuario = config.USUARIOS_PERFIL[self.cuentas[login]["perfil"]][0]
        self.conexiones[usuario].commit()

    def _rechaza(self, mensaje: str, login: str, funcion, *argumentos) -> None:
        with self.assertRaises(ErrorRegla) as error:
            self._como(login, funcion, *argumentos)
        self.assertEqual(str(error.exception), mensaje)

    def _pedir(self, login: str = "tech1", cuenta: str = BLOQUEADA) -> int:
        """Pedida y confirmada; se apunta para cancelarla o cerrarla al acabar."""
        id_solicitud = self._como(login, repositorio.crear_desbloqueo, cuenta, "normal",
                                  "Se ha bloqueado", DURACION_MIN)
        self._confirmar(login)
        self.solicitudes.append((login, id_solicitud))
        return id_solicitud

    def _aprobada(self, login: str = "tech1", iniciar: bool = True) -> int:
        """Pedida y aprobada por jefe_tech (confirmado) y, si toca, empezada (se deshace)."""
        id_solicitud = self._pedir(login)
        self._como("jefe_tech", repositorio.aprobar_solicitud, id_solicitud)
        self._confirmar("jefe_tech")
        if iniciar:
            self._como(login, repositorio.iniciar_permiso, id_solicitud)
        return id_solicitud

    def _limpiar_solicitudes(self) -> None:
        """Con la conexión real: las pendientes se cancelan y las aceptadas se gastan
        y se cierran. Así en otra pasada no sale «Ya has pedido el desbloqueo»."""
        for login, id_solicitud in self.solicitudes:
            for funcion, argumentos in ((repositorio.cancelar_solicitud, ()),
                                        (repositorio.iniciar_permiso, ()),
                                        (repositorio.cerrar_permiso, ("Prueba",))):
                try:
                    self._como(login, funcion, id_solicitud, *argumentos)
                except ErrorRegla:
                    pass

    def _fila(self, login: str = "tech1", cuenta: str = BLOQUEADA) -> dict | None:
        return next((f for f in self._como(login, repositorio.cuentas)
                     if f["login"] == cuenta), None)

    def _solicitud(self, login: str, id_solicitud: int) -> dict:
        return next(s for s in self._como(login, repositorio.mis_solicitudes)
                    if s["id_solicitud"] == id_solicitud)

    def _ultimo(self, quien: str = "jefe_seg") -> int:
        """El último id del registro que ve; lo confirmado por otras pruebas queda antes."""
        filas = self._como(quien, repositorio.consultar_registro)
        return max((f["id_registro"] for f in filas), default=0)

    def _nuevas(self, ultimo: int, quien: str = "jefe_seg") -> list[dict]:
        """Las filas posteriores a ultimo, sin las consultas al registro."""
        return [f for f in self._como(quien, repositorio.consultar_registro)
                if f["id_registro"] > ultimo and f["accion"] != "consultar_registro"]

    # crear_desbloqueo

    def test_pedir_devuelve_el_id(self):
        id_solicitud = self._pedir()
        solicitud = self._solicitud("tech1", id_solicitud)
        self.assertEqual((solicitud["tipo"], solicitud["estado"], solicitud["cuenta"]),
                         ("desbloqueo_cuenta", "pendiente", BLOQUEADA))

    def test_solo_cuentas_bloqueadas(self):
        for cuenta in ("cientifico1", DESACTIVADA):
            with self.subTest(cuenta=cuenta):
                self._rechaza(NO_BLOQUEADA, "tech1", repositorio.crear_desbloqueo, cuenta,
                              "normal", "Prueba", DURACION_MIN)
        self._rechaza(NO_VALIDA, "tech1", repositorio.crear_desbloqueo, "no_existe",
                      "normal", "Prueba", DURACION_MIN)

    def test_no_se_pide_dos_veces(self):
        self._pedir()
        self._rechaza(YA_PEDIDO, "tech1", repositorio.crear_desbloqueo, BLOQUEADA,
                      "normal", "Otra vez", DURACION_MIN)

    def test_motivo_obligatorio(self):
        self._rechaza(SIN_MOTIVO, "tech1", repositorio.crear_desbloqueo, BLOQUEADA,
                      "normal", "   ", DURACION_MIN)

    def test_otros_perfiles_no_pueden(self):
        # Solo a3i_tech tiene permiso para los procedimientos del 030
        llamadas = ((repositorio.crear_desbloqueo,
                     (BLOQUEADA, "normal", "Prueba", DURACION_MIN)),
                    (repositorio.cuentas, ()),
                    (repositorio.desbloquear_cuenta, (BLOQUEADA,)))
        for login in ("jefe_cien", "jefe_seg"):
            for funcion, argumentos in llamadas:
                with self.subTest(login=login, funcion=funcion.__name__):
                    with self.assertRaises(ErrorBaseDatos) as error:
                        self._como(login, funcion, *argumentos)
                    self.assertNotIsInstance(error.exception, ErrorRegla)

    # cuentas

    def test_lista_las_cuentas_con_su_estado(self):
        filas = self._como("tech1", repositorio.cuentas)
        estados = {f["login"]: f["estado_cuenta"] for f in filas}
        self.assertEqual((estados[BLOQUEADA], estados[DESACTIVADA], estados["cientifico1"]),
                         ("bloqueado", "desactivado", "activo"))
        self.assertEqual(set(filas[0]), COLUMNAS)

    def test_trae_la_solicitud_pedida(self):
        id_solicitud = self._pedir()
        fila = self._fila()
        self.assertEqual((fila["id_solicitud"], fila["tipo"], fila["estado"], fila["fase"]),
                         (id_solicitud, "desbloqueo_cuenta", "pendiente", None))

    # Aprobar

    def test_aprueba_el_jefe_del_perfil_de_la_cuenta(self):
        id_solicitud = self._pedir()
        for login in ("jefe_cien", "jefe_seg"):
            with self.subTest(login=login):
                self._rechaza(SIN_AUTORIDAD, login, repositorio.aprobar_solicitud, id_solicitud)
        self._como("jefe_tech", repositorio.aprobar_solicitud, id_solicitud)
        self.assertEqual(self._solicitud("tech1", id_solicitud)["estado"], "aceptada")

    def test_nadie_aprueba_la_suya(self):
        id_solicitud = self._pedir("jefe_tech")
        self._rechaza(LA_PROPIA, "jefe_tech", repositorio.aprobar_solicitud, id_solicitud)

    # desbloquear_cuenta

    def test_sin_solicitud_no_se_desbloquea(self):
        self._rechaza(SIN_PERMISO, "tech1", repositorio.desbloquear_cuenta, BLOQUEADA)

    def test_aprobado_sin_iniciar_no_se_desbloquea(self):
        self._aprobada(iniciar=False)
        self._rechaza(SIN_PERMISO, "tech1", repositorio.desbloquear_cuenta, BLOQUEADA)

    def test_desbloquea_y_gasta_el_permiso(self):
        id_solicitud = self._aprobada()
        self._como("tech1", repositorio.desbloquear_cuenta, BLOQUEADA)
        cuenta = repositorio.buscar_por_login(BLOQUEADA)
        self.assertEqual((cuenta["estado"], cuenta["intentos_fallidos"]), ("activo", 0))
        self.assertEqual(self._solicitud("tech1", id_solicitud)["fase"], "cierre")
        # La justificación sale en el registro, en la fila del cierre del permiso.
        # tech1 la ve: es suya y la solicitud es de Tech (026)
        cierre = [f for f in self._como("tech1", repositorio.consultar_registro,
                                        None, "cerrar_permiso")
                  if f["id_objeto"] == id_solicitud]
        self.assertEqual([f["detalle"] for f in cierre], [JUSTIFICACION])
        self._rechaza(NO_BLOQUEADA, "tech1", repositorio.desbloquear_cuenta, BLOQUEADA)

    def test_otro_tech_sin_permiso_propio_no_puede(self):
        self._aprobada()
        self._rechaza(SIN_PERMISO, "tech2", repositorio.desbloquear_cuenta, BLOQUEADA)

    # Registro

    def test_el_desbloqueo_queda_en_el_registro(self):
        # activar_cuenta lo ven los jefes y subjefes de perfil de Seguridad (026)
        self._aprobada()
        ultimo = self._ultimo()
        self._como("tech1", repositorio.desbloquear_cuenta, BLOQUEADA)
        activaciones = [(f["login"], f["detalle"]) for f in self._nuevas(ultimo)
                        if f["accion"] == "activar_cuenta"]
        self.assertEqual(activaciones, [(BLOQUEADA, "bloqueado -> activo")])


class PruebasEstadoFila(unittest.TestCase):

    def test_los_ocho_casos(self):
        # Cuenta bloqueada y su última solicitud de desbloqueo (las de baja y
        # reactivación, en test_rf083)
        pedir = ("—", ["pedir_desbloqueo", "pedir_baja"])
        casos = [
            ((None, None), pedir),
            (("rechazada", None), pedir),
            (("cancelada", None), pedir),
            (("caducada", None), pedir),
            (("aceptada", "cierre"), pedir),
            (("pendiente", None), ("Esperando aprobación", [])),
            (("aceptada", "autorizada"), ("Aprobada", ["desbloquear"])),
            (("aceptada", "ejecucion"), ("Aprobada", ["desbloquear"])),
        ]
        for (estado, fase), esperado in casos:
            with self.subTest(estado=estado, fase=fase):
                tipo = "desbloqueo_cuenta" if estado else None
                self.assertEqual(estado_fila("bloqueado", tipo, estado, fase), esperado)

    def test_texto_dispositivo_con_cuenta(self):
        self.assertEqual(texto_dispositivo(None, None, BLOQUEADA), f"Cuenta {BLOQUEADA}")
        self.assertEqual(texto_dispositivo("bomba_agua", 90, BLOQUEADA), f"Cuenta {BLOQUEADA}")
        self.assertEqual(texto_dispositivo(None, None, None), "—")


class PruebasControlador(unittest.TestCase):

    def setUp(self):
        self.repositorio = mock.patch.object(controlador_cuentas, "repositorio").start()
        self.reautenticacion = mock.patch.object(controlador_cuentas, "reautenticacion").start()
        self.addCleanup(mock.patch.stopall)
        self.reautenticacion.comprobar.return_value = True
        self.vista = mock.MagicMock()
        self.cuenta_bloqueada = mock.MagicMock()
        self.controlador = ControladorCuentas(self.vista, 5, login="tech1",
                                              cuenta_bloqueada=self.cuenta_bloqueada)

    def _llamadas(self) -> list[str]:
        return [nombre for nombre, *_ in self.repositorio.method_calls
                if nombre in ("iniciar_permiso", "desbloquear_cuenta")]

    def test_autorizada_inicia_y_desbloquea(self):
        self.controlador.ejecutar("desbloquear", BLOQUEADA, 7, "autorizada", "clave")
        self.reautenticacion.comprobar.assert_called_once_with(
            "tech1", "clave", self.vista.mostrar_error, self.cuenta_bloqueada)
        self.assertEqual(self._llamadas(), ["iniciar_permiso", "desbloquear_cuenta"])
        self.repositorio.iniciar_permiso.assert_called_once_with(5, 7)
        self.repositorio.desbloquear_cuenta.assert_called_once_with(5, BLOQUEADA)
        self.vista.accion_hecha.assert_called_once_with("desbloquear")
        self.repositorio.cuentas.assert_called_once_with(5)

    def test_en_ejecucion_solo_desbloquea(self):
        self.controlador.ejecutar("desbloquear", BLOQUEADA, 7, "ejecucion", "clave")
        self.assertEqual(self._llamadas(), ["desbloquear_cuenta"])

    def test_contrasena_mal_no_llama_a_nada(self):
        self.reautenticacion.comprobar.return_value = False
        self.controlador.ejecutar("desbloquear", BLOQUEADA, 7, "autorizada", "mal")
        self.assertEqual(self._llamadas(), [])
        self.vista.accion_hecha.assert_not_called()

    def test_error_de_la_bd_se_ensena_y_recarga(self):
        self.repositorio.desbloquear_cuenta.side_effect = ErrorRegla(SIN_PERMISO)
        self.controlador.ejecutar("desbloquear", BLOQUEADA, 7, "ejecucion", "clave")
        self.vista.mostrar_error.assert_called_once_with(SIN_PERMISO)
        self.repositorio.cuentas.assert_called_once_with(5)
        self.vista.accion_hecha.assert_not_called()


class PruebasAviso(unittest.TestCase):

    def test_texto_del_aviso_de_bloqueo(self):
        aviso = {"id_notificacion": 1, "tipo": "bloqueo_cuenta",
                 "fecha": datetime(2026, 12, 13, 10, 30), "nombre_afectado": "Tomás Gil",
                 "login_afectado": BLOQUEADA}
        dialogo = DialogoAvisos(None, [aviso])
        self.addCleanup(dialogo.deleteLater)
        textos = [etiqueta.text() for etiqueta in dialogo.findChildren(QLabel)]
        self.assertIn(TEXTO_AVISO, textos)
