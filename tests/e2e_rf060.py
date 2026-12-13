"""RF-060: recorrido completo de una acción restringida, con los cambios guardados de verdad.

Pide la bomba al 90 %, la aprueba jefe_cien con su contraseña, cientifico1 inicia el
permiso y envía con la suya, el simulador la mueve y estado_actuadores lo devuelve.
No va en una transacción: los usuarios de BD se esperarían entre sí (error 1205).
Deja datos que los perfiles no pueden borrar, así que va entre dos resets:

    sudo ./db/reset_db.sh
    A3I_E2E=1 python -m unittest -v tests.e2e_rf060
    sudo ./db/reset_db.sh

Sin A3I_E2E=1 se salta, y ejecutar_tests.sh no lo recoge (no empieza por test).
"""

import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.controller.controlador_actuadores import ControladorActuadores
from app.controller.controlador_permisos import ControladorPermisos
from app.controller.controlador_por_aprobar import ControladorPorAprobar
from app.controller.controlador_solicitudes import ControladorSolicitudes
from app.model import repositorio
from app.view.vista_actuadores import VistaActuadores
from app.view.vista_permisos import MENSAJE_INICIADO, VistaPermisos
from app.view.vista_por_aprobar import MENSAJE_APROBADA, VistaPorAprobar
from app.view.vista_solicitudes import MENSAJE_ENVIADA, VistaSolicitudes
from tests.bd import estado_cuentas, hay_bd

app = QApplication.instance() or QApplication([])

CIENTIFICO = ("cientifico1", "Cientifico1.Prueba")
JEFE = ("jefe_cien", "Jefe_cien.Prueba")
MOTIVO = "Recorrido RF-060"
# bomba_agua en db/017_actuadores.sql: velocidad 5 × paso del simulador 5 s = 25 por llamada
POSICIONES = [(25, "en_movimiento"), (50, "en_movimiento"), (75, "en_movimiento"),
              (90, "inmovil")]
MENSAJE_RESET = "La BD no está como tras el reset: ejecuta sudo ./db/reset_db.sh y vuelve a lanzarlo"


@unittest.skipUnless(os.environ.get("A3I_E2E") == "1", "Solo con A3I_E2E=1 (guarda cambios)")
@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class RecorridoAccionRestringida(unittest.TestCase):

    def setUp(self):
        self.ids = {login: repositorio.buscar_por_login(login)["id_usuario"]
                    for login in (CIENTIFICO[0], JEFE[0])}
        repositorio.conectar_perfil("cientificos")
        self.addCleanup(repositorio.desconectar_perfil)
        self._comprobar_reset()

    def _comprobar_reset(self) -> None:
        for login, (intentos, estado) in estado_cuentas().items():
            if (intentos, estado) != (0, "activo"):
                self.fail(f"{login}: {estado} con {intentos} fallos. {MENSAJE_RESET}")
        bomba = self._bomba()
        como_tras_el_reset = {"posicion": 0, "consigna": 0, "movimiento": "inmovil",
                              "fecha_consigna": None, "consigna_autorizada": None}
        actual = {clave: bomba[clave] for clave in como_tras_el_reset}
        if actual != como_tras_el_reset:
            self.fail(f"bomba_agua: {actual}. {MENSAJE_RESET}")

    def _bomba(self) -> dict:
        filas = repositorio.estado_actuadores(self.ids[CIENTIFICO[0]])
        return next(f for f in filas if f["nombre"] == "bomba_agua")

    def _bloqueada(self) -> None:
        self.fail("La cuenta se ha bloqueado con la contraseña correcta")

    def test_recorrido(self):
        cientifico, jefe = self.ids[CIENTIFICO[0]], self.ids[JEFE[0]]
        id_bomba = next(f["id_dispositivo"] for f in repositorio.actuadores_restringibles(cientifico)
                        if f["nombre"] == "bomba_agua")

        # i. cientifico1 pide la bomba al 90 %
        solicitudes = VistaSolicitudes("Mis solicitudes", "cientificos")
        self.controlador_solicitudes = ControladorSolicitudes(solicitudes, cientifico)
        solicitudes.accion_restringida_pedida.emit("normal", MOTIVO, 30, id_bomba, 90)
        self.assertEqual(solicitudes.mensaje.text(), MENSAJE_ENVIADA)
        fila = next(f for f in repositorio.mis_solicitudes(cientifico) if f["motivo"] == MOTIVO)
        id_solicitud = fila["id_solicitud"]
        self.assertEqual((fila["tipo"], fila["estado"], fila["dispositivo"]),
                         ("accion_restringida", "pendiente", "bomba_agua"))

        # ii. jefe_cien la aprueba con su contraseña
        por_aprobar = VistaPorAprobar("Por aprobar")
        self.controlador_aprobar = ControladorPorAprobar(
            por_aprobar, jefe, login=JEFE[0], cuenta_bloqueada=self._bloqueada)
        por_aprobar.aprobacion_pedida.emit(id_solicitud, "Visto", JEFE[1])
        self.assertEqual(por_aprobar.mensaje.text(), MENSAJE_APROBADA)

        # iii. cientifico1 inicia el permiso
        permisos = VistaPermisos("Mis permisos activos")
        self.controlador_permisos = ControladorPermisos(permisos, cientifico)
        permisos.inicio_pedido.emit(id_solicitud)
        self.assertEqual(permisos.mensaje.text(), MENSAJE_INICIADO)
        self.assertEqual(self._bomba()["consigna_autorizada"], 90)

        # iv. cientifico1 envía la orden con su contraseña
        actuadores = VistaActuadores("Actuadores")
        self.controlador_actuadores = ControladorActuadores(
            actuadores, cientifico, login=CIENTIFICO[0], cuenta_bloqueada=self._bloqueada)
        actuadores.mostrar_actuadores(repositorio.estado_actuadores(cientifico))
        actuadores.consigna_restringida_pedida.emit("bomba_agua", 90, CIENTIFICO[1])
        bomba = self._bomba()
        self.assertTrue(actuadores.mensaje.isHidden(), actuadores.mensaje.text())
        self.assertEqual((bomba["consigna"], bomba["movimiento"], bomba["consigna_autorizada"]),
                         (90, "en_movimiento", None))

        # v. el simulador la mueve y estado_actuadores lo devuelve
        for posicion, movimiento in POSICIONES:
            with self.subTest(posicion=posicion):
                repositorio.actualizar_actuadores()
                bomba = self._bomba()
                self.assertEqual((bomba["posicion"], bomba["movimiento"]), (posicion, movimiento))

        # El permiso ya está usado; tras la espera, una orden normal vuelve a valer
        actuadores.consigna_restringida_pedida.emit("bomba_agua", 90, CIENTIFICO[1])
        self.assertEqual(actuadores.mensaje.text(), "El permiso ya se ha usado")
        time.sleep(self._bomba()["espera_restante_s"] + 1)
        actuadores.consigna_pedida.emit("bomba_agua", 50)
        self.assertEqual(self._bomba()["consigna"], 50)

        self.assertEqual(estado_cuentas()[CIENTIFICO[0]], (0, "activo"))
        self.assertEqual(estado_cuentas()[JEFE[0]], (0, "activo"))


if __name__ == "__main__":
    unittest.main()
