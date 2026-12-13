"""RF-083: Tech pide la baja o la reactivación de una cuenta, la aprueba el jefe o
subjefe de perfil de la cuenta (nunca la propia cuenta afectada) y el mismo Tech la
desactiva o la reactiva con un permiso de un solo uso (permiso_cuenta, RF-085).

Mismo patrón que test_rf084: la solicitud y la aprobación se confirman; la acción
no, así que las cuentas de prueba vuelven a su estado. Al acabar, cada solicitud
confirmada se cancela o se cierra con la conexión real, para poder pasar la batería
otra vez sin reset. Las de pantalla y controlador no usan BD.

    python -m unittest -v tests.test_rf083_estado_cuentas
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton

from app import config
from app.controller import controlador_cuentas
from app.controller.controlador_cuentas import ControladorCuentas
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.vista_cuentas import VistaCuentas, estado_fila
from tests.bd import (
    CUENTA_BLOQUEADA, CUENTA_DESACTIVADA, LOGINS_PRUEBA, PruebaConTransaccion, hay_bd,
)

app = QApplication.instance() or QApplication([])

BLOQUEADA = CUENTA_BLOQUEADA[0]
DESACTIVADA = CUENTA_DESACTIVADA[0]
ACTIVA = "cientifico1"
DURACION_MIN = 30

NO_VALIDA = "Cuenta no válida"
YA_DESACTIVADA = "La cuenta ya está desactivada"
NO_DESACTIVADA = "La cuenta no está desactivada"
LA_PROPIA_BAJA = "No puedes pedir la baja de tu propia cuenta"
YA_BAJA = "Ya has pedido la baja de esta cuenta"
YA_REACTIVACION = "Ya has pedido la reactivación de esta cuenta"
SIN_MOTIVO = "El motivo es obligatorio"
SIN_PERMISO_BAJA = "No tienes un permiso para desactivar esta cuenta"
SIN_PERMISO_REACTIVAR = "No tienes un permiso para reactivar esta cuenta"
SIN_AUTORIDAD = "No tienes autoridad para decidir esta solicitud"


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

    def _pedir(self, crear, cuenta: str, login: str = "tech1") -> int:
        """Pedida y confirmada; se apunta para cancelarla o cerrarla al acabar."""
        id_solicitud = self._como(login, crear, cuenta, "normal", "Prueba", DURACION_MIN)
        self._confirmar(login)
        self.solicitudes.append((login, id_solicitud))
        return id_solicitud

    def _aprobada(self, crear, cuenta: str, aprueba: str, iniciar: bool = True) -> int:
        """Pedida por tech1 y aprobada (confirmado) y, si toca, empezada (se deshace)."""
        id_solicitud = self._pedir(crear, cuenta)
        self._como(aprueba, repositorio.aprobar_solicitud, id_solicitud)
        self._confirmar(aprueba)
        if iniciar:
            self._como("tech1", repositorio.iniciar_permiso, id_solicitud)
        return id_solicitud

    def _limpiar_solicitudes(self) -> None:
        """Con la conexión real: las pendientes se cancelan y las aceptadas se gastan
        y se cierran. Así en otra pasada no sale «Ya has pedido...»."""
        for login, id_solicitud in self.solicitudes:
            for funcion, argumentos in ((repositorio.cancelar_solicitud, ()),
                                        (repositorio.iniciar_permiso, ()),
                                        (repositorio.cerrar_permiso, ("Prueba",))):
                try:
                    self._como(login, funcion, id_solicitud, *argumentos)
                except ErrorRegla:
                    pass

    def _fila(self, cuenta: str) -> dict:
        return next(f for f in self._como("tech1", repositorio.cuentas) if f["login"] == cuenta)

    def _solicitud(self, id_solicitud: int) -> dict:
        return next(s for s in self._como("tech1", repositorio.mis_solicitudes)
                    if s["id_solicitud"] == id_solicitud)

    def _justificacion(self, id_solicitud: int) -> list[str]:
        """El cierre del permiso en el registro; tech1 lo ve porque es suyo (026)."""
        return [f["detalle"] for f in self._como("tech1", repositorio.consultar_registro,
                                                 None, "cerrar_permiso")
                if f["id_objeto"] == id_solicitud]

    def _ultimo(self, quien: str = "jefe_seg") -> int:
        """El último id del registro que ve; lo confirmado por otras pruebas queda antes."""
        filas = self._como(quien, repositorio.consultar_registro)
        return max((f["id_registro"] for f in filas), default=0)

    def _nuevas(self, ultimo: int, accion: str, quien: str = "jefe_seg") -> list[tuple]:
        """(login, detalle) de las filas de esa acción posteriores a ultimo."""
        filas = self._como(quien, repositorio.consultar_registro)
        return [(f["login"], f["detalle"]) for f in filas
                if f["id_registro"] > ultimo and f["accion"] == accion]

    # Pedir la baja

    def test_pedir_baja(self):
        for cuenta in (ACTIVA, BLOQUEADA):
            with self.subTest(cuenta=cuenta):
                id_solicitud = self._pedir(repositorio.crear_baja, cuenta)
                solicitud = self._solicitud(id_solicitud)
                self.assertEqual((solicitud["tipo"], solicitud["estado"], solicitud["cuenta"]),
                                 ("baja_usuario", "pendiente", cuenta))
                fila = self._fila(cuenta)
                self.assertEqual((fila["id_solicitud"], fila["tipo"], fila["estado"]),
                                 (id_solicitud, "baja_usuario", "pendiente"))

    def test_rechazos_de_la_baja(self):
        casos = ((LA_PROPIA_BAJA, "tech1"), (YA_DESACTIVADA, DESACTIVADA),
                 (NO_VALIDA, "no_existe"))
        for mensaje, cuenta in casos:
            with self.subTest(cuenta=cuenta):
                self._rechaza(mensaje, "tech1", repositorio.crear_baja, cuenta, "normal",
                              "Prueba", DURACION_MIN)
        self._rechaza(SIN_MOTIVO, "tech1", repositorio.crear_baja, ACTIVA, "normal", " ",
                      DURACION_MIN)
        self._pedir(repositorio.crear_baja, ACTIVA)
        self._rechaza(YA_BAJA, "tech1", repositorio.crear_baja, ACTIVA, "normal", "Otra vez",
                      DURACION_MIN)

    # Pedir la reactivación

    def test_pedir_reactivacion(self):
        id_solicitud = self._pedir(repositorio.crear_reactivacion, DESACTIVADA)
        fila = self._fila(DESACTIVADA)
        self.assertEqual((fila["id_solicitud"], fila["tipo"], fila["estado"]),
                         (id_solicitud, "reactivacion_cuenta", "pendiente"))

    def test_rechazos_de_la_reactivacion(self):
        for mensaje, cuenta in ((NO_DESACTIVADA, ACTIVA), (NO_DESACTIVADA, BLOQUEADA),
                                (NO_VALIDA, "no_existe")):
            with self.subTest(cuenta=cuenta):
                self._rechaza(mensaje, "tech1", repositorio.crear_reactivacion, cuenta,
                              "normal", "Prueba", DURACION_MIN)
        self._pedir(repositorio.crear_reactivacion, DESACTIVADA)
        self._rechaza(YA_REACTIVACION, "tech1", repositorio.crear_reactivacion, DESACTIVADA,
                      "normal", "Otra vez", DURACION_MIN)

    def test_otros_perfiles_no_pueden(self):
        # Solo a3i_tech tiene permiso para los procedimientos del 031
        llamadas = ((repositorio.crear_baja, (ACTIVA, "normal", "Prueba", DURACION_MIN)),
                    (repositorio.crear_reactivacion,
                     (DESACTIVADA, "normal", "Prueba", DURACION_MIN)),
                    (repositorio.desactivar_cuenta, (ACTIVA,)),
                    (repositorio.reactivar_cuenta, (DESACTIVADA,)),
                    (repositorio.cuentas, ()))
        for login in ("jefe_cien", "jefe_seg"):
            for funcion, argumentos in llamadas:
                with self.subTest(login=login, funcion=funcion.__name__):
                    with self.assertRaises(ErrorBaseDatos) as error:
                        self._como(login, funcion, *argumentos)
                    self.assertNotIsInstance(error.exception, ErrorRegla)

    # Quién aprueba

    def test_aprueba_la_baja_el_jefe_del_perfil_de_la_cuenta(self):
        id_solicitud = self._pedir(repositorio.crear_baja, ACTIVA)
        for login in ("jefe_tech", "jefe_seg"):
            with self.subTest(login=login):
                self._rechaza(SIN_AUTORIDAD, login, repositorio.aprobar_solicitud, id_solicitud)
        self._como("jefe_cien", repositorio.aprobar_solicitud, id_solicitud)
        self.assertEqual(self._solicitud(id_solicitud)["estado"], "aceptada")

    def test_el_jefe_afectado_no_aprueba_su_baja(self):
        id_solicitud = self._pedir(repositorio.crear_baja, "jefe_cien")
        self._rechaza(SIN_AUTORIDAD, "jefe_cien", repositorio.aprobar_solicitud, id_solicitud)
        self._como("subjefe_cien", repositorio.aprobar_solicitud, id_solicitud)
        self.assertEqual(self._solicitud(id_solicitud)["estado"], "aceptada")

    def test_aprueba_la_reactivacion_el_jefe_del_perfil_de_la_cuenta(self):
        id_solicitud = self._pedir(repositorio.crear_reactivacion, DESACTIVADA)
        for login in ("jefe_cien", "jefe_seg"):
            with self.subTest(login=login):
                self._rechaza(SIN_AUTORIDAD, login, repositorio.aprobar_solicitud, id_solicitud)
        self._como("jefe_tech", repositorio.aprobar_solicitud, id_solicitud)
        self.assertEqual(self._solicitud(id_solicitud)["estado"], "aceptada")

    # Desactivar

    def test_desactivar_sin_permiso(self):
        self._rechaza(SIN_PERMISO_BAJA, "tech1", repositorio.desactivar_cuenta, ACTIVA)
        self._rechaza(YA_DESACTIVADA, "tech1", repositorio.desactivar_cuenta, DESACTIVADA)
        self._rechaza(NO_VALIDA, "tech1", repositorio.desactivar_cuenta, "no_existe")
        self._aprobada(repositorio.crear_baja, ACTIVA, "jefe_cien", iniciar=False)
        self._rechaza(SIN_PERMISO_BAJA, "tech1", repositorio.desactivar_cuenta, ACTIVA)
        self._rechaza(SIN_PERMISO_BAJA, "tech2", repositorio.desactivar_cuenta, ACTIVA)

    def test_desactivar_gasta_el_permiso(self):
        id_solicitud = self._aprobada(repositorio.crear_baja, ACTIVA, "jefe_cien")
        ultimo = self._ultimo()
        self._como("tech1", repositorio.desactivar_cuenta, ACTIVA)
        self.assertEqual(repositorio.buscar_por_login(ACTIVA)["estado"], "desactivado")
        self.assertEqual(self._solicitud(id_solicitud)["fase"], "cierre")
        self.assertEqual(self._justificacion(id_solicitud), [f"{ACTIVA}: activo -> desactivado"])
        # Uso doble: la cuenta ya no está activa
        self._rechaza(YA_DESACTIVADA, "tech1", repositorio.desactivar_cuenta, ACTIVA)
        # desactivar_cuenta lo ven los jefes y subjefes de perfil de Seguridad (026)
        self.assertEqual(self._nuevas(ultimo, "desactivar_cuenta"),
                         [(ACTIVA, "activo -> desactivado")])

    def test_desactivar_una_bloqueada(self):
        id_solicitud = self._aprobada(repositorio.crear_baja, BLOQUEADA, "jefe_tech")
        self._como("tech1", repositorio.desactivar_cuenta, BLOQUEADA)
        self.assertEqual(repositorio.buscar_por_login(BLOQUEADA)["estado"], "desactivado")
        self.assertEqual(self._justificacion(id_solicitud),
                         [f"{BLOQUEADA}: bloqueado -> desactivado"])

    # Reactivar

    def test_reactivar_sin_permiso(self):
        self._rechaza(SIN_PERMISO_REACTIVAR, "tech1", repositorio.reactivar_cuenta, DESACTIVADA)
        self._rechaza(NO_DESACTIVADA, "tech1", repositorio.reactivar_cuenta, ACTIVA)
        self._rechaza(NO_VALIDA, "tech1", repositorio.reactivar_cuenta, "no_existe")
        self._aprobada(repositorio.crear_reactivacion, DESACTIVADA, "jefe_tech", iniciar=False)
        self._rechaza(SIN_PERMISO_REACTIVAR, "tech1", repositorio.reactivar_cuenta, DESACTIVADA)
        self._rechaza(SIN_PERMISO_REACTIVAR, "tech2", repositorio.reactivar_cuenta, DESACTIVADA)

    def test_reactivar_gasta_el_permiso(self):
        id_solicitud = self._aprobada(repositorio.crear_reactivacion, DESACTIVADA, "jefe_tech")
        ultimo = self._ultimo()
        self._como("tech1", repositorio.reactivar_cuenta, DESACTIVADA)
        cuenta = repositorio.buscar_por_login(DESACTIVADA)
        self.assertEqual((cuenta["estado"], cuenta["intentos_fallidos"]), ("activo", 0))
        self.assertEqual(self._solicitud(id_solicitud)["fase"], "cierre")
        self.assertEqual(self._justificacion(id_solicitud),
                         [f"{DESACTIVADA}: desactivado -> activo"])
        self._rechaza(NO_DESACTIVADA, "tech1", repositorio.reactivar_cuenta, DESACTIVADA)
        self.assertEqual(self._nuevas(ultimo, "activar_cuenta"),
                         [(DESACTIVADA, "desactivado -> activo")])


class PruebasEstadoFila(unittest.TestCase):

    def test_sin_solicitud_viva_segun_la_cuenta(self):
        # La activa también puede pedir el cambio de nivel (RF-026)
        pedidos = {"bloqueado": ["pedir_desbloqueo", "pedir_baja"],
                   "activo": ["pedir_baja", "pedir_cambio_nivel"],
                   "desactivado": ["pedir_reactivacion"]}
        muertas = [(None, None, None)] + [
            (tipo, estado, fase)
            for tipo in ("desbloqueo_cuenta", "baja_usuario", "reactivacion_cuenta")
            for estado, fase in (("rechazada", None), ("cancelada", None),
                                 ("caducada", None), ("aceptada", "cierre"))]
        for cuenta, acciones in pedidos.items():
            for solicitud in muertas:
                with self.subTest(cuenta=cuenta, solicitud=solicitud):
                    self.assertEqual(estado_fila(cuenta, *solicitud), ("—", acciones))

    def test_pendiente_sin_acciones(self):
        for cuenta, tipo in (("bloqueado", "desbloqueo_cuenta"), ("activo", "baja_usuario"),
                             ("desactivado", "reactivacion_cuenta")):
            with self.subTest(tipo=tipo):
                self.assertEqual(estado_fila(cuenta, tipo, "pendiente", None),
                                 ("Esperando aprobación", []))

    def test_aprobada_segun_el_tipo(self):
        casos = (("bloqueado", "desbloqueo_cuenta", "desbloquear"),
                 ("activo", "baja_usuario", "desactivar"),
                 ("bloqueado", "baja_usuario", "desactivar"),
                 ("desactivado", "reactivacion_cuenta", "reactivar"))
        for cuenta, tipo, accion in casos:
            for fase in ("autorizada", "ejecucion"):
                with self.subTest(tipo=tipo, fase=fase):
                    self.assertEqual(estado_fila(cuenta, tipo, "aceptada", fase),
                                     ("Aprobada", [accion]))


def _fila(login: str, estado_cuenta: str, **solicitud) -> dict:
    datos = {"login": login, "nombre": login, "perfil": "tech", "sector": "general",
             "estado_cuenta": estado_cuenta, "id_solicitud": None, "tipo": None,
             "estado": None, "fase": None, "nivel_pedido": None, "nivel": 1}
    datos.update(solicitud)
    return datos


class PruebasVista(unittest.TestCase):

    def setUp(self):
        self.vista = VistaCuentas("Cuentas")
        self.addCleanup(self.vista.deleteLater)

    def _botones(self, fila: int) -> list[QPushButton]:
        caja = self.vista.tabla.cellWidget(fila, self.vista.tabla.columnCount() - 1)
        return caja.findChildren(QPushButton) if caja is not None else []

    def test_botones_segun_la_cuenta_y_la_propia_sin_botones(self):
        self.vista.mostrar_cuentas([
            _fila(BLOQUEADA, "bloqueado"),
            _fila(ACTIVA, "activo"),
            _fila(DESACTIVADA, "desactivado"),
            _fila("tech1", "activo"),
        ], "tech1")
        textos = [[b.text() for b in self._botones(i)] for i in range(4)]
        self.assertEqual(textos, [["Pedir desbloqueo", "Pedir baja"],
                                  ["Pedir baja", "Pedir cambio de nivel"],
                                  ["Pedir reactivación"], []])

    def test_desactivar_pregunta_y_pide_la_contrasena(self):
        self.vista.mostrar_cuentas([_fila(ACTIVA, "activo", id_solicitud=9, tipo="baja_usuario",
                                          estado="aceptada", fase="autorizada")], "tech1")
        preguntas, emitidas = [], []
        self.vista.confirmar = mock.Mock(side_effect=lambda p, t: preguntas.append(p) or True)
        self.vista.pedir_contrasena_accion = mock.Mock(return_value="clave")
        self.vista.ejecucion_pedida.connect(lambda *datos: emitidas.append(datos))
        boton, = self._botones(0)
        self.assertEqual(boton.text(), "Desactivar")
        boton.click()
        self.assertEqual(preguntas, [f"¿Desactivar la cuenta {ACTIVA}?"])
        self.assertEqual(emitidas, [("desactivar", ACTIVA, 9, "autorizada", "clave")])

    def test_reactivar_pregunta(self):
        self.vista.mostrar_cuentas([_fila(DESACTIVADA, "desactivado", id_solicitud=4,
                                          tipo="reactivacion_cuenta", estado="aceptada",
                                          fase="ejecucion")])
        self.vista.confirmar = mock.Mock(return_value=False)
        boton, = self._botones(0)
        boton.click()
        self.vista.confirmar.assert_called_once_with(f"¿Reactivar la cuenta {DESACTIVADA}?",
                                                     "Reactivar")


class PruebasControlador(unittest.TestCase):

    def setUp(self):
        self.repositorio = mock.patch.object(controlador_cuentas, "repositorio").start()
        self.reautenticacion = mock.patch.object(controlador_cuentas, "reautenticacion").start()
        self.addCleanup(mock.patch.stopall)
        self.reautenticacion.comprobar.return_value = True
        self.vista = mock.MagicMock()
        self.controlador = ControladorCuentas(self.vista, 5, login="tech1",
                                              cuenta_bloqueada=mock.MagicMock())

    def _llamadas(self) -> list[str]:
        return [nombre for nombre, *_ in self.repositorio.method_calls
                if nombre != "cuentas"]

    def test_las_tres_acciones(self):
        for accion, funcion in (("desbloquear", "desbloquear_cuenta"),
                                ("desactivar", "desactivar_cuenta"),
                                ("reactivar", "reactivar_cuenta")):
            for fase, esperadas in (("autorizada", ["iniciar_permiso", funcion]),
                                    ("ejecucion", [funcion])):
                with self.subTest(accion=accion, fase=fase):
                    self.repositorio.reset_mock()
                    self.vista.reset_mock()
                    self.controlador.ejecutar(accion, ACTIVA, 7, fase, "clave")
                    self.assertEqual(self._llamadas(), esperadas)
                    getattr(self.repositorio, funcion).assert_called_once_with(5, ACTIVA)
                    self.vista.accion_hecha.assert_called_once_with(accion)
                    self.repositorio.cuentas.assert_called_once_with(5)

    def test_contrasena_mal_no_llama_a_nada(self):
        self.reautenticacion.comprobar.return_value = False
        for accion in ("desbloquear", "desactivar", "reactivar"):
            with self.subTest(accion=accion):
                self.controlador.ejecutar(accion, ACTIVA, 7, "autorizada", "mal")
        self.assertEqual(self._llamadas(), [])
        self.vista.accion_hecha.assert_not_called()

    def test_error_de_la_accion_se_ensena_y_recarga(self):
        self.repositorio.desactivar_cuenta.side_effect = ErrorRegla(SIN_PERMISO_BAJA)
        self.controlador.ejecutar("desactivar", ACTIVA, 7, "ejecucion", "clave")
        self.vista.mostrar_error.assert_called_once_with(SIN_PERMISO_BAJA)
        self.repositorio.cuentas.assert_called_once_with(5)
        self.vista.accion_hecha.assert_not_called()

    def test_pedir_cada_tipo(self):
        for tipo, funcion in (("desbloqueo_cuenta", "crear_desbloqueo"),
                              ("baja_usuario", "crear_baja"),
                              ("reactivacion_cuenta", "crear_reactivacion")):
            with self.subTest(tipo=tipo):
                self.repositorio.reset_mock()
                self.controlador.pedir(tipo, ACTIVA, "alta", "Motivo", 30)
                getattr(self.repositorio, funcion).assert_called_once_with(
                    5, ACTIVA, "alta", "Motivo", 30)

    def test_accion_desconocida_da_error_sin_pedir_la_contrasena(self):
        with self.assertRaises(KeyError):
            self.controlador.ejecutar("borrar", ACTIVA, 7, "autorizada", "clave")
        self.reautenticacion.comprobar.assert_not_called()
        self.assertEqual(self._llamadas(), [])

    def test_tipo_desconocido_da_error(self):
        with self.assertRaises(KeyError):
            self.controlador.pedir("otro_tipo", ACTIVA, "normal", "Motivo", 30)
        self.assertEqual(self._llamadas(), [])

    def test_error_al_pedir_se_ensena_y_recarga(self):
        self.repositorio.crear_baja.side_effect = ErrorRegla(YA_BAJA)
        self.controlador.pedir("baja_usuario", ACTIVA, "normal", "Motivo", 30)
        self.vista.mostrar_error.assert_called_once_with(YA_BAJA)
        self.repositorio.cuentas.assert_called_once_with(5)
        self.vista.peticion_enviada.assert_not_called()
