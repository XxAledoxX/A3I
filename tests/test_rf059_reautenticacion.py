"""RF-059: volver a pedir la contraseña en las acciones críticas.

Las de BD usan la BD de prueba recién reseteada (./db/reset_db.sh), se saltan
si MariaDB no está disponible y van en una transacción que se deshace al
acabar. Las demás no usan BD y van con Qt sin pantalla.

Los fallos los escribe a3i_login en la fila del usuario y las acciones las
hace el usuario del perfil, que bloquea esa misma fila por las claves ajenas:
en la misma transacción se esperarían el uno al otro. Por eso, cuando hay
fallos, la acción se simula y la contraseña se comprueba en la BD de verdad.

    python -m unittest -v tests.test_rf059_reautenticacion
"""

import os
from datetime import datetime
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QApplication, QLineEdit

from app import config
from app.controller import controlador_actuadores, controlador_login, controlador_por_aprobar
from app.controller import reautenticacion
from app.controller.controlador_actuadores import ControladorActuadores
from app.controller.controlador_login import MENSAJE_BLOQUEADA, ControladorLogin
from app.controller.controlador_por_aprobar import ControladorPorAprobar
from app.controller.reautenticacion import MENSAJE_INCORRECTA
from app.model import autenticacion, repositorio
from app.model.autenticacion import Reautenticacion
from app.model.usuario import Usuario
from app.view.dialogo_contrasena import MENSAJE_VACIA, DialogoContrasena, pedir_contrasena
from app.view.vista_actuadores import VistaActuadores
from app.view.vista_por_aprobar import ETIQUETA_COMENTARIO, MENSAJE_APROBADA, VistaPorAprobar
from tests.bd import PruebaConTransaccion, estado_cuentas, hay_bd

app = QApplication.instance() or QApplication([])

MAXIMO = config.MAX_INTENTOS_FALLIDOS

# Cuentas de db/003_datos_prueba.sql
CIENTIFICO = ("cientifico1", "Cientifico1.Prueba")
JEFE = ("jefe_cien", "Jefe_cien.Prueba")

PREGUNTA_ORDEN = "¿Poner la bomba de agua al 90 %? Se usará tu permiso."


def _borrar(widget) -> None:
    widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def actuador(autorizada: int | None = 90) -> dict:
    return {"nombre": "bomba_agua", "sector": "cientifico", "posicion": 40, "consigna": 40,
            "movimiento": "inmovil", "estado": "operativo", "velocidad": 10,
            "max_normal": 80, "max_restringida": 95, "espera_restante_s": 0,
            "consigna_autorizada": autorizada}


def solicitud(id_solicitud: int) -> dict:
    return {"id_solicitud": id_solicitud, "fecha_creacion": datetime(2026, 12, 8, 10, 0), "prioridad": "normal",
            "tipo": "accion_restringida", "solicitante": "Lucía Herrera",
            "sector": "cientifico", "dispositivo": "bomba_agua", "duracion_min": 30,
            "motivo": "Prueba"}


class _ConCuentas(PruebaConTransaccion):
    """Exige las cuentas recién creadas: los contadores se comparan con 0."""

    def setUp(self):
        super().setUp()
        for login, (intentos, estado) in estado_cuentas().items():
            if estado != "activo" or intentos:
                self.skipTest(f"{login} no está como recién creada: ejecuta ./db/reset_db.sh")
        self.bloqueos: list[bool] = []

    def _intentos(self, login: str) -> tuple:
        return estado_cuentas()[login]

    def _fallar(self, login: str, veces: int) -> None:
        for _ in range(veces):
            autenticacion.comprobar_contrasena(login, "incorrecta")

    def _bloqueada(self) -> None:
        self.bloqueos.append(True)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasComprobar(_ConCuentas):
    """comprobar_contrasena contra las cuentas de verdad."""

    def test_correcta(self):
        self.assertIs(autenticacion.comprobar_contrasena(*CIENTIFICO), Reautenticacion.CORRECTA)
        self.assertEqual(self._intentos("cientifico1"), (0, "activo"))

    def test_incorrecta_suma_un_fallo(self):
        self.assertIs(autenticacion.comprobar_contrasena("cientifico1", "mala"),
                      Reautenticacion.INCORRECTA)
        self.assertEqual(self._intentos("cientifico1"), (1, "activo"))

    def test_correcta_pone_el_contador_a_cero(self):
        self._fallar("cientifico1", 2)
        self.assertIs(autenticacion.comprobar_contrasena(*CIENTIFICO), Reautenticacion.CORRECTA)
        self.assertEqual(self._intentos("cientifico1"), (0, "activo"))

    def test_con_4_fallos_la_correcta_pone_el_contador_a_cero(self):
        self._fallar("cientifico1", MAXIMO - 1)
        self.assertIs(autenticacion.comprobar_contrasena(*CIENTIFICO), Reautenticacion.CORRECTA)
        self.assertEqual(self._intentos("cientifico1"), (0, "activo"))

    def test_con_4_fallos_otro_fallo_bloquea(self):
        self._fallar("cientifico1", MAXIMO - 1)
        self.assertIs(autenticacion.comprobar_contrasena("cientifico1", "mala"),
                      Reautenticacion.BLOQUEADA)
        self.assertEqual(self._intentos("cientifico1"), (MAXIMO, "bloqueado"))

    def test_bloqueada_ni_con_la_correcta(self):
        self._fallar("cientifico1", MAXIMO)
        self.assertIs(autenticacion.comprobar_contrasena(*CIENTIFICO), Reautenticacion.BLOQUEADA)
        self.assertEqual(self._intentos("cientifico1"), (MAXIMO, "bloqueado"))

    def test_los_fallos_cuentan_igual_que_en_el_login(self):
        self._fallar("cientifico1", 2)
        autenticacion.autenticar("cientifico1", "mala")
        self.assertEqual(self._intentos("cientifico1"), (3, "activo"))
        self.assertIsNotNone(autenticacion.autenticar(*CIENTIFICO))
        self.assertEqual(self._intentos("cientifico1"), (0, "activo"))

    def test_la_contrasena_de_otro_no_sirve(self):
        self.assertIs(autenticacion.comprobar_contrasena("cientifico1", JEFE[1]),
                      Reautenticacion.INCORRECTA)
        self.assertEqual(self._intentos("cientifico1"), (1, "activo"))
        self.assertEqual(self._intentos("jefe_cien"), (0, "activo"))

    def test_cuenta_que_no_existe(self):
        self.assertIs(autenticacion.comprobar_contrasena("no_existe", "Lo.que_sea1"),
                      Reautenticacion.BLOQUEADA)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasAprobar(_ConCuentas):
    """«Aprobar» con la contraseña comprobada en la BD; la aprobación, simulada."""

    def setUp(self):
        super().setUp()
        self.vista = VistaPorAprobar("Por aprobar")
        self.addCleanup(_borrar, self.vista)
        self.repositorio = mock.patch.object(controlador_por_aprobar, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.repositorio.por_aprobar.return_value = [solicitud(1)]
        self.controlador = ControladorPorAprobar(self.vista, 9, login="jefe_cien",
                                                 cuenta_bloqueada=self._bloqueada)

    def _aprobar(self, contrasena: str) -> None:
        self.vista.aprobacion_pedida.emit(1, "Visto", contrasena)

    def test_correcta_aprueba_y_pone_el_contador_a_cero(self):
        self._fallar("jefe_cien", 2)
        self._aprobar(JEFE[1])
        self.repositorio.aprobar_solicitud.assert_called_once_with(9, 1, "Visto")
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_APROBADA)
        self.assertEqual(self._intentos("jefe_cien"), (0, "activo"))

    def test_incorrecta_no_aprueba_y_suma_un_fallo(self):
        self._aprobar("mala")
        self.repositorio.aprobar_solicitud.assert_not_called()
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_INCORRECTA)
        self.assertEqual(self._intentos("jefe_cien"), (1, "activo"))
        self.assertEqual(self.bloqueos, [])

    def test_con_4_fallos_otro_fallo_bloquea_y_cierra(self):
        self._fallar("jefe_cien", MAXIMO - 1)
        self._aprobar("mala")
        self.repositorio.aprobar_solicitud.assert_not_called()
        self.assertEqual(self._intentos("jefe_cien"), (MAXIMO, "bloqueado"))
        self.assertEqual(self.bloqueos, [True])

    def test_con_4_fallos_la_correcta_aprueba(self):
        self._fallar("jefe_cien", MAXIMO - 1)
        self._aprobar(JEFE[1])
        self.repositorio.aprobar_solicitud.assert_called_once()
        self.assertEqual(self._intentos("jefe_cien"), (0, "activo"))

    def test_se_comprueba_la_del_usuario_de_la_sesion(self):
        # La contraseña de otra cuenta no vale, aunque sea correcta para esa cuenta
        self._aprobar(CIENTIFICO[1])
        self.repositorio.aprobar_solicitud.assert_not_called()
        self.assertEqual(self._intentos("jefe_cien"), (1, "activo"))
        self.assertEqual(self._intentos("cientifico1"), (0, "activo"))

    def test_rechazar_no_pide_contrasena(self):
        self.vista.rechazo_pedido.emit(1, "")
        self.repositorio.rechazar_solicitud.assert_called_once_with(9, 1, "")
        self.assertEqual(self._intentos("jefe_cien"), (0, "activo"))

    def test_cancelar_no_aprueba_ni_cuenta(self):
        self.vista.mostrar_solicitudes([solicitud(1)])
        with mock.patch.object(self.vista, "pedir_aprobacion", return_value=None):
            self.vista.pedir_decision(1, "Lucía Herrera", True)
        self.repositorio.aprobar_solicitud.assert_not_called()
        self.assertEqual(self._intentos("jefe_cien"), (0, "activo"))


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasOrden(_ConCuentas):
    """La orden con permiso, con la contraseña comprobada en la BD; el envío, simulado."""

    def setUp(self):
        super().setUp()
        self.vista = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, self.vista)
        self.repositorio = mock.patch.object(controlador_actuadores, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.controlador = ControladorActuadores(self.vista, 7, login="cientifico1",
                                                 cuenta_bloqueada=self._bloqueada)
        self.vista.mostrar_actuadores([actuador()])

    def _ordenar(self, contrasena: str) -> None:
        self.vista.consigna_restringida_pedida.emit("bomba_agua", 90, contrasena)

    def test_correcta_envia(self):
        self._fallar("cientifico1", 1)
        self._ordenar(CIENTIFICO[1])
        self.repositorio.fijar_consigna.assert_called_once_with(7, "bomba_agua", 90)
        self.assertEqual(self._intentos("cientifico1"), (0, "activo"))

    def test_incorrecta_no_envia(self):
        self._ordenar("mala")
        self.repositorio.fijar_consigna.assert_not_called()
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_INCORRECTA)
        self.assertEqual(self._intentos("cientifico1"), (1, "activo"))

    def test_con_4_fallos_otro_fallo_bloquea_y_cierra(self):
        self._fallar("cientifico1", MAXIMO - 1)
        self._ordenar("mala")
        self.repositorio.fijar_consigna.assert_not_called()
        self.assertEqual(self._intentos("cientifico1"), (MAXIMO, "bloqueado"))
        self.assertEqual(self.bloqueos, [True])

    def test_orden_normal_no_pide_contrasena(self):
        self.vista.consigna_pedida.emit("bomba_agua", 70)
        self.repositorio.fijar_consigna.assert_called_once_with(7, "bomba_agua", 70)
        self.assertEqual(self._intentos("cientifico1"), (0, "activo"))


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasDeVerdad(_ConCuentas):
    """Sin fallos no se escribe en la fila del usuario: la acción va a la BD de verdad."""

    def setUp(self):
        super().setUp()
        self.ids = {login: repositorio.buscar_por_login(login)["id_usuario"]
                    for login in ("cientifico1", "jefe_cien")}
        mock.patch.object(repositorio, "_perfil_conectado", "cientificos").start()
        self.addCleanup(mock.patch.stopall)

    def test_aprobar_y_dar_la_orden(self):
        bomba = next(f["id_dispositivo"] for f in
                     repositorio.actuadores_restringibles(self.ids["cientifico1"])
                     if f["nombre"] == "bomba_agua")
        id_solicitud = repositorio.crear_accion_restringida(
            self.ids["cientifico1"], bomba, 90, "normal", "Prueba", 30)

        por_aprobar = VistaPorAprobar("Por aprobar")
        self.addCleanup(_borrar, por_aprobar)
        # Se guarda: si no, se borra y la señal se queda sin nadie que la reciba
        self.controlador_aprobar = ControladorPorAprobar(
            por_aprobar, self.ids["jefe_cien"], login="jefe_cien",
            cuenta_bloqueada=self._bloqueada)
        por_aprobar.aprobacion_pedida.emit(id_solicitud, "", JEFE[1])
        self.assertEqual(por_aprobar.mensaje.text(), MENSAJE_APROBADA)

        repositorio.iniciar_permiso(self.ids["cientifico1"], id_solicitud)
        actuadores = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, actuadores)
        self.controlador_orden = ControladorActuadores(
            actuadores, self.ids["cientifico1"], login="cientifico1",
            cuenta_bloqueada=self._bloqueada)
        actuadores.consigna_restringida_pedida.emit("bomba_agua", 90, CIENTIFICO[1])
        filas = repositorio.estado_actuadores(self.ids["cientifico1"])
        bomba_ahora = next(f for f in filas if f["nombre"] == "bomba_agua")
        self.assertEqual(bomba_ahora["consigna"], 90)
        self.assertIsNone(bomba_ahora["consigna_autorizada"])
        self.assertEqual(self._intentos("cientifico1"), (0, "activo"))
        self.assertEqual(self._intentos("jefe_cien"), (0, "activo"))


class PruebasComprobarControlador(unittest.TestCase):
    """reautenticacion.comprobar con el resultado simulado."""

    def setUp(self):
        self.errores: list[str] = []
        self.bloqueos: list[bool] = []
        self.comprobar = mock.patch.object(reautenticacion.autenticacion,
                                           "comprobar_contrasena").start()
        self.addCleanup(mock.patch.stopall)

    def _comprobar(self) -> bool:
        return reautenticacion.comprobar("cientifico1", "secreta", self.errores.append,
                                         lambda: self.bloqueos.append(True))

    def test_resultados(self):
        casos = [
            (Reautenticacion.CORRECTA, True, [], []),
            (Reautenticacion.INCORRECTA, False, [MENSAJE_INCORRECTA], []),
            (Reautenticacion.BLOQUEADA, False, [], [True]),
        ]
        for resultado, sigue, errores, bloqueos in casos:
            with self.subTest(resultado=resultado):
                self.errores.clear()
                self.bloqueos.clear()
                self.comprobar.return_value = resultado
                self.assertEqual(self._comprobar(), sigue)
                self.assertEqual(self.errores, errores)
                self.assertEqual(self.bloqueos, bloqueos)
        self.comprobar.assert_called_with("cientifico1", "secreta")

    def test_sin_conexion(self):
        self.comprobar.side_effect = repositorio.ErrorBaseDatos()
        self.assertFalse(self._comprobar())
        self.assertEqual(self.errores, [reautenticacion.MENSAJE_SIN_CONEXION])
        self.assertEqual(self.bloqueos, [])

    def test_la_contrasena_no_se_guarda_ni_sale_en_mensajes(self):
        vista = VistaPorAprobar("Por aprobar")
        self.addCleanup(_borrar, vista)
        mock.patch.object(controlador_por_aprobar, "repositorio").start()
        controlador = ControladorPorAprobar(vista, 9, login="jefe_cien",
                                            cuenta_bloqueada=mock.Mock())
        for resultado in Reautenticacion:
            self.comprobar.return_value = resultado
            vista.aprobacion_pedida.emit(1, "", "Muy.Secreta9")
            self.assertNotIn("Muy.Secreta9", vista.mensaje.text())
        for objeto in (controlador, vista):
            self.assertNotIn("Muy.Secreta9", [v for v in vars(objeto).values()
                                              if isinstance(v, str)])


class PruebasVistas(unittest.TestCase):
    """Qué cuadro abre cada botón; el cuadro se simula."""

    def setUp(self):
        self.actuadores = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, self.actuadores)
        self.actuadores.mostrar_actuadores([actuador()])
        self.tarjeta = self.actuadores.tarjetas["bomba_agua"]
        self.emitidas: list[tuple] = []
        self.actuadores.consigna_pedida.connect(lambda *a: self.emitidas.append(("normal", *a)))
        self.actuadores.consigna_restringida_pedida.connect(
            lambda *a: self.emitidas.append(("permiso", *a)))

    def _enviar(self, valor: int, contrasena: str | None = "secreta"):
        self.tarjeta.indicador.rueda.setValue(valor)
        with mock.patch.object(self.actuadores, "pedir_contrasena",
                               return_value=contrasena) as pedir, \
                mock.patch.object(self.actuadores, "confirmar", return_value=True) as confirmar:
            self.tarjeta.enviar.click()
        return pedir, confirmar

    def test_orden_con_permiso_pide_contrasena(self):
        pedir, confirmar = self._enviar(90)
        pedir.assert_called_once_with(PREGUNTA_ORDEN)
        confirmar.assert_not_called()
        self.assertEqual(self.emitidas, [("permiso", "bomba_agua", 90, "secreta")])

    def test_orden_normal_no_pide_contrasena(self):
        pedir, confirmar = self._enviar(70)
        pedir.assert_not_called()
        confirmar.assert_called_once_with("¿Poner la bomba de agua al 70 %?")
        self.assertEqual(self.emitidas, [("normal", "bomba_agua", 70)])

    def test_cancelar_la_orden_no_hace_nada(self):
        self._enviar(90, contrasena=None)
        self.assertEqual(self.emitidas, [])

    def test_aprobar_pide_comentario_y_contrasena(self):
        vista = VistaPorAprobar("Por aprobar")
        self.addCleanup(_borrar, vista)
        emitidas = []
        vista.aprobacion_pedida.connect(lambda *a: emitidas.append(a))
        with mock.patch.object(vista, "pedir_aprobacion",
                               return_value=("Visto", "secreta")) as pedir:
            vista.pedir_decision(4, "Lucía Herrera", True)
        pedir.assert_called_once_with("Aprobar solicitud",
                                      "¿Aprobar la solicitud de Lucía Herrera?")
        self.assertEqual(emitidas, [(4, "Visto", "secreta")])

    def test_rechazar_no_pide_contrasena(self):
        vista = VistaPorAprobar("Por aprobar")
        self.addCleanup(_borrar, vista)
        emitidas = []
        vista.rechazo_pedido.connect(lambda *a: emitidas.append(a))
        with mock.patch.object(vista, "pedir_aprobacion") as pedir, \
                mock.patch.object(vista, "pedir_comentario", return_value="No"):
            vista.pedir_decision(4, "Lucía Herrera", False)
        pedir.assert_not_called()
        self.assertEqual(emitidas, [(4, "No")])


class PruebasCuadro(unittest.TestCase):
    """El cuadro de verdad, abierto con exec y manejado desde un temporizador."""

    def _con_cuadro(self, accion, *argumentos) -> tuple | None:
        def manejar():
            dialogo = QApplication.activeModalWidget()
            accion(dialogo)
        QTimer.singleShot(0, manejar)
        return pedir_contrasena(None, *argumentos)

    def test_campo_oculto(self):
        dialogo = DialogoContrasena(None, "Enviar consigna", PREGUNTA_ORDEN)
        self.addCleanup(_borrar, dialogo)
        self.assertEqual(dialogo.contrasena.echoMode(), QLineEdit.Password)
        self.assertIsNone(dialogo.comentario)

    def test_vacia_no_cierra_y_avisa(self):
        vistos = []

        def accion(dialogo):
            dialogo.aceptar.click()
            vistos.append((dialogo.isVisible(), dialogo.error.isVisible(), dialogo.error.text()))
            dialogo.contrasena.setText("secreta")
            dialogo.aceptar.click()

        resultado = self._con_cuadro(accion, "Enviar consigna", PREGUNTA_ORDEN)
        self.assertEqual(vistos, [(True, True, MENSAJE_VACIA)])
        self.assertEqual(resultado, ("", "secreta"))

    def test_vacia_no_llega_a_comprobarse(self):
        vista = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, vista)
        vista.mostrar_actuadores([actuador()])
        with mock.patch.object(controlador_actuadores, "repositorio"), \
                mock.patch.object(reautenticacion.autenticacion,
                                  "comprobar_contrasena") as comprobar:
            controlador = ControladorActuadores(vista, 7, login="cientifico1",
                                                cuenta_bloqueada=mock.Mock())
            tarjeta = vista.tarjetas["bomba_agua"]
            tarjeta.indicador.rueda.setValue(90)

            def accion(dialogo):
                dialogo.aceptar.click()
                dialogo.cancelar.click()

            QTimer.singleShot(0, lambda: accion(QApplication.activeModalWidget()))
            tarjeta.enviar.click()
        comprobar.assert_not_called()
        self.assertIsNotNone(controlador)

    def test_aprobar_con_comentario(self):
        def accion(dialogo):
            dialogo.comentario.setText("Visto")
            dialogo.contrasena.setText("secreta")
            dialogo.aceptar.click()

        resultado = self._con_cuadro(accion, "Aprobar solicitud", "¿Aprobar?",
                                     ETIQUETA_COMENTARIO)
        self.assertEqual(resultado, ("Visto", "secreta"))

    def test_cancelar(self):
        def accion(dialogo):
            dialogo.contrasena.setText("secreta")
            dialogo.cancelar.click()

        self.assertIsNone(self._con_cuadro(accion, "Enviar consigna", PREGUNTA_ORDEN))


class PruebasSesion(unittest.TestCase):
    """Con la cuenta bloqueada se cierra la sesión; el resto se simula."""

    def setUp(self):
        self.controlador = ControladorLogin()
        usuario = Usuario(id_usuario=9, nombre="Pablo Serrano", login="jefe_cien",
                          perfil="cientificos", nivel=3, rango="jefe_perfil")
        mock.patch.object(controlador_login.autenticacion, "autenticar",
                          return_value=usuario).start()
        self.repositorio = mock.patch.object(controlador_por_aprobar, "repositorio").start()
        self.comprobar = mock.patch.object(reautenticacion.autenticacion,
                                           "comprobar_contrasena").start()
        self.addCleanup(mock.patch.stopall)
        self.controlador.iniciar_sesion("jefe_cien", "Jefe_cien.Prueba")
        self.addCleanup(self._cerrar)

    def _cerrar(self) -> None:
        if self.controlador.ventana_principal is not None:
            self.controlador.cerrar_sesion()
        self.controlador.ventana_login.close()
        _borrar(self.controlador.ventana_login)

    def test_bloqueada_cierra_la_sesion_y_avisa(self):
        self.comprobar.return_value = Reautenticacion.BLOQUEADA
        vista = self.controlador.ventana_principal.por_aprobar
        vista.aprobacion_pedida.emit(1, "", "mala")
        self.comprobar.assert_called_once_with("jefe_cien", "mala")
        self.repositorio.aprobar_solicitud.assert_not_called()
        self.assertIsNone(self.controlador.ventana_principal)
        self.assertTrue(self.controlador.ventana_login.isVisible())
        self.assertEqual(self.controlador.ventana_login.error.text(), MENSAJE_BLOQUEADA)

    def test_incorrecta_no_cierra(self):
        self.comprobar.return_value = Reautenticacion.INCORRECTA
        vista = self.controlador.ventana_principal.por_aprobar
        vista.aprobacion_pedida.emit(1, "", "mala")
        self.assertIsNotNone(self.controlador.ventana_principal)
        self.assertEqual(vista.mensaje.text(), MENSAJE_INCORRECTA)

    def test_los_controladores_usan_el_login_de_la_sesion(self):
        for controlador in (self.controlador.controlador_por_aprobar,
                            self.controlador.controlador_actuadores):
            with self.subTest(controlador=type(controlador).__name__):
                self.assertEqual(controlador.login, "jefe_cien")
                self.assertEqual(controlador.cuenta_bloqueada,
                                 self.controlador.cuenta_bloqueada)


if __name__ == "__main__":
    unittest.main()
