"""RF-043: Tech cambia el detector de llama sin solicitud y se avisa a los jefes.

Las de BD van en una transacción que se deshace al acabar. Las del panel, el
controlador y los avisos no usan BD.

    python -m unittest -v tests.test_rf043_excepcion_llama
"""

import os
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app import config
from app.controller import controlador_llama
from app.controller.controlador_llama import MENSAJE_SIN_CONEXION, ControladorLlama
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.dialogo_avisos import texto_aviso
from app.view.panel_equipos import PanelEquipos
from app.view.ventana_principal import VentanaPrincipal
from tests.bd import LOGINS_PRUEBA, PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

# Jefe y subjefe de perfil de Seguridad y de Tech
AVISADOS = {"jefe_seg", "subjefe_seg", "jefe_tech", "subjefe_tech"}


@unittest.skipUnless(hay_bd() and config.DB_PASSWORD_SIMULADOR, "Sin BD o sin a3i_simulador")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}

    def _como(self, login: str, funcion, *argumentos):
        cuenta = self.cuentas[login]
        with mock.patch.object(repositorio, "_perfil_conectado", cuenta["perfil"]):
            return funcion(cuenta["id_usuario"], *argumentos)

    def _cambiar(self, login: str, estado: str, motivo: str = "Cambio de sensor",
                 dispositivo: str = "detector_llama") -> None:
        self._como(login, repositorio.cambiar_estado_llama, dispositivo, estado, motivo)

    def _rechaza(self, mensaje: str, login: str, *argumentos) -> None:
        with self.assertRaises(ErrorRegla) as error:
            self._cambiar(login, *argumentos)
        self.assertEqual(str(error.exception), mensaje)

    def _estado_detector(self, login: str = "jefe_tech") -> str:
        equipos = self._como(login, repositorio.estado_equipos)
        return next(e["estado"] for e in equipos if e["nombre"] == "detector_llama")

    def _avisos_llama(self, login: str) -> list[dict]:
        return [a for a in self._como(login, repositorio.mis_notificaciones)
                if a["tipo"] == "cambio_llama"]

    def test_tech_del_sector_lo_cambia_y_avisa(self):
        self._cambiar("tech2", "mantenimiento", "  Cambio de sensor ")
        self.assertEqual(self._estado_detector(), "mantenimiento")
        for login in LOGINS_PRUEBA:
            with self.subTest(login=login):
                avisos = self._avisos_llama(login)
                if login in AVISADOS:
                    self.assertEqual([(a["detalle"], a["login_afectado"]) for a in avisos],
                                     [("En mantenimiento: Cambio de sensor", "tech2")])
                else:
                    self.assertEqual(avisos, [])

    def test_vuelve_a_operativo(self):
        self._cambiar("tech2", "mantenimiento")
        self._cambiar("tech2", "operativo", "Sensor nuevo")
        self.assertEqual(self._estado_detector(), "operativo")
        self.assertEqual(self._avisos_llama("jefe_seg")[0]["detalle"], "Operativo: Sensor nuevo")

    def test_el_jefe_no_se_avisa_a_si_mismo(self):
        self._cambiar("jefe_tech", "mantenimiento")
        self.assertEqual(self._avisos_llama("jefe_tech"), [])
        self.assertEqual(len(self._avisos_llama("subjefe_tech")), 1)

    def test_solo_tech_del_sector_del_detector(self):
        for login in ("tech1", "subjefe_tech"):
            with self.subTest(login=login):
                self._rechaza("Solo puedes cambiar los detectores de llama de tu sector",
                              login, "mantenimiento")

    def test_solo_detectores_de_llama(self):
        self._rechaza("Solo puedes cambiar los detectores de llama de tu sector",
                      "tech2", "mantenimiento", "x", "turbina")

    def test_estado_y_motivo(self):
        self._rechaza("Estado no válido", "tech2", "sin_conexion")
        self._rechaza("Estado no válido", "tech2", "a_revisar")
        for motivo in ("", "   ", None):
            with self.subTest(motivo=motivo):
                self._rechaza("El motivo es obligatorio", "tech2", "mantenimiento", motivo)
        self._rechaza("El detector ya está en ese estado", "tech2", "operativo")

    def test_otros_perfiles_no_pueden(self):
        for login in ("jefe_cien", "jefe_seg"):
            with self.subTest(login=login), self.assertRaises(ErrorBaseDatos) as error:
                self._cambiar(login, "mantenimiento")
            # Es la falta de permiso, no una regla del procedimiento
            self.assertNotIsInstance(error.exception, ErrorRegla)

    def test_en_mantenimiento_el_fuego_sigue_avisando(self):
        self._cambiar("tech2", "mantenimiento")
        id_llama = next(v["id_variable"] for v in repositorio.variables_simulador()
                        if v["nombre"] == "llama")
        repositorio.insertar_lectura(id_llama, 1)
        alertas = self._como("jefe_seg", repositorio.alertas_usuario, 1)
        self.assertTrue(any(a["variable"] == "llama" and a["estado"] == "pendiente"
                            for a in alertas))


def _equipos(estado: str) -> list[dict]:
    return [{"nombre": "detector_llama", "sector": "critico", "estado": estado},
            {"nombre": "turbina", "sector": "critico", "estado": "operativo"}]


class PruebasPanel(unittest.TestCase):

    def setUp(self):
        self.panel = PanelEquipos("Dispositivos")

    def _activos(self) -> set[str]:
        return {estado for estado, boton in self.panel.botones_llama.items()
                if boton.isEnabled()}

    def test_sin_detector_no_salen_los_botones(self):
        self.panel.mostrar_equipos([{"nombre": "turbina", "sector": "critico",
                                     "estado": "operativo"}])
        self.assertTrue(self.panel.caja_llama.isHidden())

    def test_apagado_el_del_estado_actual(self):
        for estado, activos in (("operativo", {"mantenimiento"}),
                                ("mantenimiento", {"operativo"}),
                                ("a_revisar", {"operativo", "mantenimiento"})):
            with self.subTest(estado=estado):
                self.panel.mostrar_equipos(_equipos(estado))
                self.assertFalse(self.panel.caja_llama.isHidden())
                self.assertEqual(self._activos(), activos)

    def test_pide_el_motivo_y_emite(self):
        pedidos = []
        self.panel.cambio_llama_pedido.connect(lambda *a: pedidos.append(a))
        self.panel.mostrar_equipos(_equipos("operativo"))
        with mock.patch.object(self.panel, "pedir_motivo", return_value=" Cambio "):
            self.panel.botones_llama["mantenimiento"].click()
        with mock.patch.object(self.panel, "pedir_motivo", return_value=None):
            self.panel.botones_llama["mantenimiento"].click()
        with mock.patch.object(self.panel, "pedir_motivo", return_value="  "):
            self.panel.botones_llama["mantenimiento"].click()
        self.assertEqual(pedidos, [("detector_llama", "mantenimiento", "Cambio")])
        self.assertEqual(self.panel.mensaje_llama.text(), "El motivo es obligatorio.")


class PruebasControlador(unittest.TestCase):

    def setUp(self):
        self.panel = PanelEquipos("Dispositivos")
        self.repositorio = mock.patch.object(controlador_llama, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.refrescar = mock.Mock()
        self.controlador = ControladorLlama(self.panel, 11, self.refrescar)

    def test_cambia_y_refresca(self):
        self.panel.cambio_llama_pedido.emit("detector_llama", "mantenimiento", "Cambio")
        self.repositorio.cambiar_estado_llama.assert_called_once_with(
            11, "detector_llama", "mantenimiento", "Cambio")
        self.refrescar.assert_called_once_with()
        self.assertIn("Se ha avisado a los jefes", self.panel.mensaje_llama.text())

    def test_error_de_regla_y_sin_conexion(self):
        self.repositorio.cambiar_estado_llama.side_effect = ErrorRegla("El detector ya está en ese estado")
        self.panel.cambio_llama_pedido.emit("detector_llama", "operativo", "x")
        self.assertEqual(self.panel.mensaje_llama.text(), "El detector ya está en ese estado")
        self.repositorio.cambiar_estado_llama.side_effect = ErrorBaseDatos()
        self.panel.cambio_llama_pedido.emit("detector_llama", "operativo", "x")
        self.assertEqual(self.panel.mensaje_llama.text(), MENSAJE_SIN_CONEXION)
        self.refrescar.assert_not_called()


def _aviso(tipo: str, detalle: str | None = None) -> dict:
    return {"id_notificacion": 1, "tipo": tipo, "fecha": datetime(2026, 12, 9, 10, 30),
            "detalle": detalle, "nombre_afectado": "Pablo Navarro", "login_afectado": "tech2"}


class PruebasAvisos(unittest.TestCase):

    def test_texto_del_aviso_de_la_llama(self):
        self.assertEqual(
            texto_aviso(_aviso("cambio_llama", "En mantenimiento: Cambio de sensor")),
            "Detector de llama · En mantenimiento: Cambio de sensor · Pablo Navarro (tech2)"
            " · 09/12/2026 10:30")

    def test_texto_de_la_cabecera(self):
        ventana = VentanaPrincipal("tech", "jefe_perfil")
        ventana.mostrar_avisos([_aviso("bloqueo_cuenta")])
        self.assertEqual(ventana.aviso_cuentas.text(), "1 cuenta bloqueada")
        ventana.mostrar_avisos([_aviso("bloqueo_cuenta"), _aviso("cambio_llama", "x")])
        self.assertEqual(ventana.aviso_cuentas.text(), "2 avisos")
        ventana.mostrar_avisos([_aviso("cambio_llama", "x")])
        self.assertEqual(ventana.aviso_cuentas.text(), "1 aviso")


if __name__ == "__main__":
    unittest.main()
