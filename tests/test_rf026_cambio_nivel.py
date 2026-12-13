"""RF-026: Tech pide el cambio de nivel de una cuenta, lo aprueba el jefe o subjefe de
perfil de Seguridad con nivel 4 (nunca la propia cuenta afectada) y el mismo Tech pone
el nivel aprobado con un permiso de un solo uso (permiso_cuenta, RF-085).

Mismo patrón que test_rf083: la solicitud y la aprobación se confirman; el cambio no,
así que las cuentas de prueba vuelven a su nivel. Al acabar, cada solicitud confirmada
se cancela o se cierra con la conexión real, para poder pasar la batería otra vez sin
reset. Las de pantalla y controlador no usan BD.

    python -m unittest -v tests.test_rf026_cambio_nivel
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
from app.view.vista_cuentas import DialogoPeticion, VistaCuentas, estado_fila
from app.view.vista_solicitudes import texto_dispositivo
from tests.bd import (
    CUENTA_BLOQUEADA, CUENTA_DESACTIVADA, LOGINS_PRUEBA, PruebaConTransaccion, hay_bd,
)

app = QApplication.instance() or QApplication([])

BLOQUEADA = CUENTA_BLOQUEADA[0]
DESACTIVADA = CUENTA_DESACTIVADA[0]
# cientifico1: nivel 2, en el sector «cientifico», de nivel 2
CUENTA = "cientifico1"
NIVEL_ACTUAL = 2
NIVEL_NUEVO = 3
DURACION_MIN = 30

NO_VALIDA = "Cuenta no válida"
EL_PROPIO = "No puedes pedir el cambio de tu propio nivel"
NO_ACTIVA = "La cuenta no está activa"
FUERA_DE_RANGO = "El nivel tiene que estar entre 1 y 4"
MISMO_NIVEL = "La cuenta ya tiene ese nivel"
MENOR_QUE_EL_SECTOR = "El nivel no puede ser menor que el del sector de la cuenta"
YA_PEDIDO = "Ya has pedido un cambio de nivel para esta cuenta"
SIN_MOTIVO = "El motivo es obligatorio"
SIN_PERMISO = "No tienes un permiso para cambiar el nivel de esta cuenta"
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

    def _crear(self, cuenta: str, nivel: int, motivo: str = "Prueba", login: str = "tech1"):
        return self._como(login, repositorio.crear_cambio_nivel, cuenta, nivel, "normal",
                          motivo, DURACION_MIN)

    def _pedir(self, cuenta: str = CUENTA, nivel: int = NIVEL_NUEVO) -> int:
        """Pedida por tech1 y confirmada; se apunta para cancelarla o cerrarla al acabar."""
        id_solicitud = self._crear(cuenta, nivel)
        self._confirmar("tech1")
        self.solicitudes.append(("tech1", id_solicitud))
        return id_solicitud

    def _aprobada(self, iniciar: bool = True) -> int:
        """Pedida y aprobada por jefe_seg (confirmado) y, si toca, empezada (se deshace)."""
        id_solicitud = self._pedir()
        self._como("jefe_seg", repositorio.aprobar_solicitud, id_solicitud)
        self._confirmar("jefe_seg")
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

    def _fila(self, cuenta: str = CUENTA) -> dict:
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

    # Pedir

    def test_pedir_guarda_el_nivel(self):
        id_solicitud = self._pedir()
        solicitud = self._solicitud(id_solicitud)
        self.assertEqual((solicitud["tipo"], solicitud["estado"], solicitud["cuenta"],
                          solicitud["nivel"]),
                         ("cambio_nivel", "pendiente", CUENTA, NIVEL_NUEVO))
        fila = self._fila()
        self.assertEqual((fila["id_solicitud"], fila["tipo"], fila["estado"],
                          fila["nivel_pedido"], fila["nivel"]),
                         (id_solicitud, "cambio_nivel", "pendiente", NIVEL_NUEVO, NIVEL_ACTUAL))

    def test_rechazos_al_pedir(self):
        casos = ((NO_VALIDA, "no_existe", NIVEL_NUEVO),
                 (EL_PROPIO, "tech1", 2),
                 (NO_ACTIVA, BLOQUEADA, 2),
                 (NO_ACTIVA, DESACTIVADA, 2),
                 (FUERA_DE_RANGO, CUENTA, 0),
                 (FUERA_DE_RANGO, CUENTA, 5),
                 (MISMO_NIVEL, CUENTA, NIVEL_ACTUAL),
                 (MENOR_QUE_EL_SECTOR, CUENTA, 1))
        for mensaje, cuenta, nivel in casos:
            with self.subTest(cuenta=cuenta, nivel=nivel):
                self._rechaza(mensaje, "tech1", repositorio.crear_cambio_nivel, cuenta, nivel,
                              "normal", "Prueba", DURACION_MIN)
        self._rechaza(SIN_MOTIVO, "tech1", repositorio.crear_cambio_nivel, CUENTA,
                      NIVEL_NUEVO, "normal", " ", DURACION_MIN)
        self._pedir()
        self._rechaza(YA_PEDIDO, "tech1", repositorio.crear_cambio_nivel, CUENTA, 4,
                      "normal", "Otra vez", DURACION_MIN)

    def test_otros_perfiles_no_pueden(self):
        # Solo a3i_tech tiene permiso para los procedimientos del 032
        llamadas = ((repositorio.crear_cambio_nivel,
                     (CUENTA, NIVEL_NUEVO, "normal", "Prueba", DURACION_MIN)),
                    (repositorio.cambiar_nivel, (CUENTA,)))
        for login in ("jefe_cien", "jefe_seg"):
            for funcion, argumentos in llamadas:
                with self.subTest(login=login, funcion=funcion.__name__):
                    with self.assertRaises(ErrorBaseDatos) as error:
                        self._como(login, funcion, *argumentos)
                    self.assertNotIsInstance(error.exception, ErrorRegla)

    # Quién aprueba

    def test_aprueba_seguridad_con_nivel_4(self):
        id_solicitud = self._pedir()
        for login in ("jefesector_seg", "jefe_cien", "jefe_tech"):
            with self.subTest(login=login):
                self._rechaza(SIN_AUTORIDAD, login, repositorio.aprobar_solicitud, id_solicitud)
        self._como("subjefe_seg", repositorio.aprobar_solicitud, id_solicitud)
        self.assertEqual(self._solicitud(id_solicitud)["estado"], "aceptada")

    def test_el_jefe_afectado_no_aprueba_su_cambio(self):
        id_solicitud = self._pedir("jefe_seg", 3)
        self._rechaza(SIN_AUTORIDAD, "jefe_seg", repositorio.aprobar_solicitud, id_solicitud)
        self._como("subjefe_seg", repositorio.aprobar_solicitud, id_solicitud)
        self.assertEqual(self._solicitud(id_solicitud)["estado"], "aceptada")

    # Cambiar

    def test_cambiar_sin_permiso(self):
        self._rechaza(SIN_PERMISO, "tech1", repositorio.cambiar_nivel, CUENTA)
        self._rechaza(NO_ACTIVA, "tech1", repositorio.cambiar_nivel, BLOQUEADA)
        self._rechaza(NO_VALIDA, "tech1", repositorio.cambiar_nivel, "no_existe")
        # Aprobado pero sin iniciar, y con otro Tech
        self._aprobada(iniciar=False)
        self._rechaza(SIN_PERMISO, "tech1", repositorio.cambiar_nivel, CUENTA)
        self._rechaza(SIN_PERMISO, "tech2", repositorio.cambiar_nivel, CUENTA)

    def test_cambiar_pone_el_nivel_aprobado(self):
        id_solicitud = self._aprobada()
        ultimo = self._ultimo()
        self._como("tech1", repositorio.cambiar_nivel, CUENTA)
        self.assertEqual(repositorio.buscar_por_login(CUENTA)["nivel"], NIVEL_NUEVO)
        self.assertEqual(self._solicitud(id_solicitud)["fase"], "cierre")
        self.assertEqual(self._justificacion(id_solicitud),
                         [f"{CUENTA}: nivel {NIVEL_ACTUAL} -> {NIVEL_NUEVO}"])
        # Uso doble: el permiso ya está cerrado
        self._rechaza(SIN_PERMISO, "tech1", repositorio.cambiar_nivel, CUENTA)
        # cambiar_nivel lo ven los jefes y subjefes de perfil de Seguridad (026)
        self.assertEqual(self._nuevas(ultimo, "cambiar_nivel"),
                         [(CUENTA, f"nivel {NIVEL_ACTUAL} -> {NIVEL_NUEVO}, empleado -> empleado")])


class PruebasEstadoFila(unittest.TestCase):

    def test_activa_puede_pedir_el_cambio(self):
        self.assertEqual(estado_fila("activo", None, None, None),
                         ("—", ["pedir_baja", "pedir_cambio_nivel"]))
        for cuenta in ("bloqueado", "desactivado"):
            with self.subTest(cuenta=cuenta):
                self.assertNotIn("pedir_cambio_nivel", estado_fila(cuenta, None, None, None)[1])

    def test_segun_la_solicitud(self):
        casos = ((("pendiente", None), ("Esperando aprobación", [])),
                 (("aceptada", "autorizada"), ("Aprobada", ["cambiar_nivel"])),
                 (("aceptada", "ejecucion"), ("Aprobada", ["cambiar_nivel"])),
                 (("aceptada", "cierre"), ("—", ["pedir_baja", "pedir_cambio_nivel"])),
                 (("rechazada", None), ("—", ["pedir_baja", "pedir_cambio_nivel"])))
        for (estado, fase), esperado in casos:
            with self.subTest(estado=estado, fase=fase):
                self.assertEqual(estado_fila("activo", "cambio_nivel", estado, fase), esperado)

    def test_texto_dispositivo_con_nivel(self):
        self.assertEqual(texto_dispositivo(None, None, CUENTA, 3), f"Cuenta {CUENTA} · nivel 3")
        self.assertEqual(texto_dispositivo(None, None, CUENTA, None), f"Cuenta {CUENTA}")


def _fila(login: str, estado_cuenta: str, nivel: int = NIVEL_ACTUAL, **solicitud) -> dict:
    datos = {"login": login, "nombre": login, "perfil": "cientificos", "sector": "cientifico",
             "estado_cuenta": estado_cuenta, "id_solicitud": None, "tipo": None,
             "estado": None, "fase": None, "nivel_pedido": None, "nivel": nivel}
    datos.update(solicitud)
    return datos


class PruebasVista(unittest.TestCase):

    def setUp(self):
        self.vista = VistaCuentas("Cuentas")
        self.addCleanup(self.vista.deleteLater)

    def _botones(self, fila: int) -> list[QPushButton]:
        caja = self.vista.tabla.cellWidget(fila, self.vista.tabla.columnCount() - 1)
        return caja.findChildren(QPushButton) if caja is not None else []

    def test_columna_nivel(self):
        self.vista.mostrar_cuentas([_fila(CUENTA, "activo")], "tech1")
        columna = [self.vista.tabla.horizontalHeaderItem(j).text()
                   for j in range(self.vista.tabla.columnCount())].index("Nivel")
        self.assertEqual(self.vista.tabla.item(0, columna).text(), str(NIVEL_ACTUAL))

    def test_el_dialogo_empieza_en_el_nivel_actual(self):
        dialogo = DialogoPeticion(None, "Pedir cambio de nivel", CUENTA, NIVEL_ACTUAL)
        self.addCleanup(dialogo.deleteLater)
        self.assertEqual((dialogo.nivel.minimum(), dialogo.nivel.maximum(),
                          dialogo.nivel.value()), (1, 4, NIVEL_ACTUAL))
        dialogo.nivel.setValue(4)
        self.assertEqual(dialogo.datos()[3], 4)
        sin_nivel = DialogoPeticion(None, "Pedir baja", CUENTA)
        self.addCleanup(sin_nivel.deleteLater)
        self.assertIsNone(sin_nivel.nivel)
        self.assertEqual(sin_nivel.datos()[3], 0)

    def test_pedir_cambio_emite_el_nivel(self):
        self.vista.mostrar_cuentas([_fila(CUENTA, "activo")], "tech1")
        self.vista.pedir_datos = mock.Mock(return_value=("alta", "Motivo", 30, 4))
        emitidas = []
        self.vista.peticion_pedida.connect(lambda *datos: emitidas.append(datos))
        boton = next(b for b in self._botones(0) if b.text() == "Pedir cambio de nivel")
        boton.click()
        self.vista.pedir_datos.assert_called_once_with("Pedir cambio de nivel", CUENTA,
                                                       NIVEL_ACTUAL)
        self.assertEqual(emitidas, [("cambio_nivel", CUENTA, "alta", "Motivo", 30, 4)])

    def test_cambiar_pregunta_con_el_nivel_y_pide_la_contrasena(self):
        self.vista.mostrar_cuentas([_fila(CUENTA, "activo", id_solicitud=9,
                                          tipo="cambio_nivel", estado="aceptada",
                                          fase="autorizada", nivel_pedido=NIVEL_NUEVO)], "tech1")
        self.vista.confirmar = mock.Mock(return_value=True)
        self.vista.pedir_contrasena_accion = mock.Mock(return_value="clave")
        emitidas = []
        self.vista.ejecucion_pedida.connect(lambda *datos: emitidas.append(datos))
        boton, = self._botones(0)
        self.assertEqual(boton.text(), "Cambiar nivel")
        boton.click()
        self.vista.confirmar.assert_called_once_with(
            f"¿Cambiar el nivel de {CUENTA} a {NIVEL_NUEVO}?", "Cambiar nivel")
        self.assertEqual(emitidas, [("cambiar_nivel", CUENTA, 9, "autorizada", "clave")])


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
        return [nombre for nombre, *_ in self.repositorio.method_calls if nombre != "cuentas"]

    def test_pedir_lleva_el_nivel(self):
        self.controlador.pedir("cambio_nivel", CUENTA, "alta", "Motivo", 30, 4)
        self.repositorio.crear_cambio_nivel.assert_called_once_with(
            5, CUENTA, 4, "alta", "Motivo", 30)
        self.vista.peticion_enviada.assert_called_once()

    def test_los_otros_tipos_no_llevan_nivel(self):
        self.controlador.pedir("baja_usuario", CUENTA, "alta", "Motivo", 30, 0)
        self.repositorio.crear_baja.assert_called_once_with(5, CUENTA, "alta", "Motivo", 30)

    def test_cambiar_nivel(self):
        for fase, esperadas in (("autorizada", ["iniciar_permiso", "cambiar_nivel"]),
                                ("ejecucion", ["cambiar_nivel"])):
            with self.subTest(fase=fase):
                self.repositorio.reset_mock()
                self.vista.reset_mock()
                self.controlador.ejecutar("cambiar_nivel", CUENTA, 7, fase, "clave")
                self.assertEqual(self._llamadas(), esperadas)
                self.repositorio.cambiar_nivel.assert_called_once_with(5, CUENTA)
                self.vista.accion_hecha.assert_called_once_with("cambiar_nivel")
                self.repositorio.cuentas.assert_called_once_with(5)

    def test_accion_desconocida_antes_de_la_contrasena(self):
        with self.assertRaises(KeyError):
            self.controlador.ejecutar("subir_nivel", CUENTA, 7, "autorizada", "clave")
        self.reautenticacion.comprobar.assert_not_called()
        self.assertEqual(self._llamadas(), [])

    def test_error_se_ensena_y_recarga(self):
        self.repositorio.cambiar_nivel.side_effect = ErrorRegla(SIN_PERMISO)
        self.controlador.ejecutar("cambiar_nivel", CUENTA, 7, "ejecucion", "clave")
        self.vista.mostrar_error.assert_called_once_with(SIN_PERMISO)
        self.repositorio.cuentas.assert_called_once_with(5)
        self.vista.accion_hecha.assert_not_called()
