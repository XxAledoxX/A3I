"""RF-044: pruebas del detector de llama en las pantallas, con la BD.

HU-08: todos los perfiles ven el fuego en su panel y en la cabecera, y salta la
alarma que gestiona Seguridad. HU-29: Tech cambia el detector desde su pantalla
y los jefes reciben el aviso. Todo va en una transacción que se deshace.

    python -m unittest -v tests.test_rf044_llama
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app import config
from app.controller.controlador_fuego import ControladorFuego, _pedir_fuego
from app.controller.controlador_llama import ControladorLlama
from app.model import repositorio
from app.view.dialogo_avisos import texto_aviso
from app.view.panel_equipos import PanelEquipos
from app.view.panel_planta import ETIQUETAS_SECTOR, PanelPlanta
from app.view.panel_seguridad import PanelSeguridad
from app.view.ventana_principal import VentanaPrincipal
from tests.bd import LOGINS_PRUEBA, PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

# Panel principal de cada perfil
PANEL = {"cientificos": PanelPlanta, "seguridad": PanelSeguridad, "tech": PanelEquipos}
FUEGO_SECTOR_3 = "Fuego · " + ETIQUETAS_SECTOR["critico"]


@unittest.skipUnless(hay_bd() and config.DB_PASSWORD_SIMULADOR, "Sin BD o sin a3i_simulador")
class PruebasLlama(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}
        # Paneles y ventanas vivos hasta el final, si no Qt borra sus etiquetas
        self.vivos = []
        self.id_llama = next(v["id_variable"] for v in repositorio.variables_simulador()
                             if v["nombre"] == "llama")

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _llama(self, valor: int) -> None:
        repositorio.insertar_lectura(self.id_llama, valor)

    def _tarjeta_llama(self, login: str):
        panel = self._panel(login)
        # El panel de planta tiene una tarjeta por variable; los otros dos, solo la llama
        return panel.tarjetas["llama"] if isinstance(panel, PanelPlanta) else panel.llama

    def _panel(self, login: str):
        """El panel principal del usuario con los datos de ahora."""
        perfil = self.cuentas[login]["perfil"]
        panel = PANEL[perfil]("Panel")
        self.vivos.append(panel)
        with self._como(login):
            lecturas, _, equipos = repositorio.datos_panel(self._id(login))
        panel.mostrar_lecturas(lecturas)
        if perfil == "tech":
            panel.mostrar_equipos(equipos)
        return panel

    def _cabecera(self, login: str) -> VentanaPrincipal:
        """La ventana con el aviso de fuego, refrescado como lo haría el hilo."""
        cuenta = self.cuentas[login]
        ventana = VentanaPrincipal(cuenta["perfil"], cuenta["rango"])
        controlador = ControladorFuego(ventana, self._id(login))
        controlador.sectores_con_fuego.connect(ventana.mostrar_fuego)
        with self._como(login):
            controlador._mostrar(*_pedir_fuego(self._id(login)))
        self.vivos += [ventana, controlador]
        return ventana

    def _alerta_llama(self, login: str) -> dict | None:
        with self._como(login):
            alertas = repositorio.alertas_usuario(self._id(login), 1)
        return next((a for a in alertas
                     if a["variable"] == "llama" and a["estado"] != "resuelta"), None)

    # HU-08

    def test_todos_ven_el_fuego(self):
        self._llama(1)
        for login in ("cientifico1", "seguridad1", "tech1", "jefe_cien", "jefe_tech"):
            with self.subTest(login=login):
                tarjeta = self._tarjeta_llama(login)
                self.assertEqual(tarjeta.valor.text(), "Fuego")
                self.assertEqual(tarjeta.estado.text(), "Fuego detectado")
                ventana = self._cabecera(login)
                self.assertFalse(ventana.aviso_fuego.isHidden())
                self.assertEqual(ventana.aviso_fuego.text(), FUEGO_SECTOR_3)

    def test_sin_fuego_no_hay_aviso(self):
        self._llama(0)
        tarjeta = self._tarjeta_llama("seguridad1")
        self.assertEqual((tarjeta.valor.text(), tarjeta.estado.text()), ("Sin fuego", "Normal"))
        self.assertTrue(self._cabecera("seguridad1").aviso_fuego.isHidden())

    def test_al_apagarse_la_alarma_sigue_hasta_resolverla(self):
        self._llama(1)
        self._llama(0)
        self.assertTrue(self._cabecera("cientifico1").aviso_fuego.isHidden())
        self.assertEqual(self._tarjeta_llama("cientifico1").valor.text(), "Sin fuego")
        # Quién la gestiona lo prueban las de RF-040
        alerta = self._alerta_llama("jefe_seg")
        self.assertEqual((alerta["tipo"], alerta["estado"]), ("alarma", "pendiente"))

    # HU-29

    def _pantalla_tech(self, login: str) -> PanelEquipos:
        """Panel de Tech con su controlador; al cambiar, vuelve a pedir los equipos."""
        panel = self._panel(login)

        def refrescar():
            with self._como(login):
                panel.mostrar_equipos(repositorio.estado_equipos(self._id(login)))

        self.controlador_llama = ControladorLlama(panel, self._id(login), refrescar)
        return panel

    def _pulsar(self, login: str, panel: PanelEquipos, estado: str, motivo: str) -> None:
        with self._como(login), mock.patch.object(panel, "pedir_motivo", return_value=motivo):
            panel.botones_llama[estado].click()

    def test_tech_lo_pone_en_mantenimiento_y_vuelve(self):
        panel = self._pantalla_tech("tech2")
        self.assertFalse(panel.caja_llama.isHidden())
        self.assertFalse(panel.botones_llama["operativo"].isEnabled())

        self._pulsar("tech2", panel, "mantenimiento", "Cambio de sensor")
        self.assertIn("Se ha avisado a los jefes", panel.mensaje_llama.text())
        self.assertEqual(panel.estados["detector_llama"].text(), "En mantenimiento")
        self.assertFalse(panel.botones_llama["mantenimiento"].isEnabled())

        self._pulsar("tech2", panel, "operativo", "Sensor nuevo")
        self.assertEqual(panel.estados["detector_llama"].text(), "Operativo")
        self.assertTrue(panel.botones_llama["mantenimiento"].isEnabled())

    def test_los_jefes_ven_el_aviso(self):
        panel = self._pantalla_tech("tech2")
        self._pulsar("tech2", panel, "mantenimiento", "Cambio de sensor")
        for login in ("jefe_seg", "subjefe_seg", "jefe_tech", "subjefe_tech"):
            with self.subTest(login=login), self._como(login):
                avisos = repositorio.mis_notificaciones(self._id(login))
                ventana = VentanaPrincipal(self.cuentas[login]["perfil"], self.cuentas[login]["rango"])
                ventana.mostrar_avisos(avisos)
                # Puede haber también avisos de cuentas: entonces se cuentan todos
                self.assertEqual(ventana.aviso_cuentas.text(),
                                 "1 aviso" if len(avisos) == 1 else f"{len(avisos)} avisos")
                de_la_llama = [a for a in avisos if a["tipo"] == "cambio_llama"]
                self.assertEqual(len(de_la_llama), 1)
                self.assertTrue(texto_aviso(de_la_llama[0]).startswith(
                    "Detector de llama · En mantenimiento: Cambio de sensor · "
                    f"{self.cuentas['tech2']['nombre']} (tech2)"))

    def test_en_mantenimiento_el_fuego_se_sigue_viendo(self):
        panel = self._pantalla_tech("tech2")
        self._pulsar("tech2", panel, "mantenimiento", "Cambio de sensor")
        self._llama(1)
        self.assertEqual(self._cabecera("seguridad1").aviso_fuego.text(), FUEGO_SECTOR_3)
        self.assertEqual(self._tarjeta_llama("tech2").valor.text(), "Fuego")
        self.assertEqual(self._alerta_llama("jefe_seg")["tipo"], "alarma")

    def test_tech_de_otro_sector_no_tiene_botones(self):
        panel = self._pantalla_tech("tech1")
        self.assertTrue(panel.caja_llama.isHidden())
        # Sigue viendo la llama, que es de nivel 1
        self.assertEqual(panel.llama.valor.text(), "Sin fuego")


if __name__ == "__main__":
    unittest.main()
