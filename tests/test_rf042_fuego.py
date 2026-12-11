"""RF-042: fuego por sector y aviso de fuego en la cabecera de los tres perfiles.

Las de BD van en una transacción que se deshace al acabar. Las de la ventana y
el controlador no usan BD.

    python -m unittest -v tests.test_rf042_fuego
"""

import gc
import os
import time
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app import config
from app.controller import controlador_fuego
from app.controller.controlador_fuego import ControladorFuego
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos
from app.view.ventana_principal import VentanaPrincipal
from tests.bd import LOGINS_PRUEBA, PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

COLUMNAS = {"sector", "nivel", "estado", "fuego", "fecha_hora"}


@unittest.skipUnless(hay_bd() and config.DB_PASSWORD_SIMULADOR, "Sin BD o sin a3i_simulador")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}
        self.id_llama = next(v["id_variable"] for v in repositorio.variables_simulador()
                             if v["nombre"] == "llama")

    def _fuego(self, login: str, perfil: str | None = None) -> list[dict]:
        cuenta = self.cuentas[login]
        with mock.patch.object(repositorio, "_perfil_conectado", perfil or cuenta["perfil"]):
            return repositorio.fuego_sectores(cuenta["id_usuario"])

    def test_columnas_y_un_sector(self):
        filas = self._fuego("cientifico1")
        self.assertEqual(len(filas), 1)
        self.assertEqual(set(filas[0]), COLUMNAS)
        self.assertEqual((filas[0]["sector"], filas[0]["nivel"]), ("critico", 3))

    def test_todos_los_perfiles_ven_el_fuego(self):
        repositorio.insertar_lectura(self.id_llama, 1)
        for login in LOGINS_PRUEBA:
            with self.subTest(login=login):
                self.assertEqual([(f["sector"], f["fuego"]) for f in self._fuego(login)],
                                 [("critico", 1)])

    def test_se_apaga_con_la_lectura_siguiente(self):
        repositorio.insertar_lectura(self.id_llama, 1)
        repositorio.insertar_lectura(self.id_llama, 0)
        self.assertEqual(self._fuego("tech1")[0]["fuego"], 0)

    def test_con_el_usuario_de_bd_de_otro_perfil(self):
        self.assertEqual(self._fuego("tech1", perfil="seguridad"), [])

    def test_cuenta_bloqueada(self):
        cuenta = repositorio.buscar_por_login("tech_bloqueado")
        with mock.patch.object(repositorio, "_perfil_conectado", "tech"):
            self.assertEqual(repositorio.fuego_sectores(cuenta["id_usuario"]), [])


class PruebasVentana(unittest.TestCase):

    def test_oculto_al_empezar(self):
        ventana = VentanaPrincipal("tech", "empleado")
        self.assertTrue(ventana.aviso_fuego.isHidden())

    def test_sectores_con_fuego(self):
        ventana = VentanaPrincipal("seguridad", "empleado")
        ventana.mostrar_fuego(["critico"])
        self.assertFalse(ventana.aviso_fuego.isHidden())
        self.assertEqual(ventana.aviso_fuego.text(), "Fuego · Sector 3 · Crítico")
        ventana.mostrar_fuego([])
        self.assertTrue(ventana.aviso_fuego.isHidden())

    def test_adonde_lleva(self):
        for perfil, seccion in (("cientificos", "Avisos y alarmas"),
                                ("seguridad", "Avisos y alarmas"), ("tech", "Dispositivos")):
            with self.subTest(perfil=perfil):
                ventana = VentanaPrincipal(perfil, "empleado")
                ventana.mostrar_fuego(["critico"])
                ventana.aviso_fuego.click()
                self.assertEqual(ventana.botones_menu.checkedButton().text(), seccion)


def _esperar(condicion, segundos: float = 2) -> bool:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        app.processEvents()
        if condicion():
            return True
    return False


class PruebasControlador(unittest.TestCase):

    def setUp(self):
        self.ventana = VentanaPrincipal("tech", "empleado")
        self.repositorio = mock.patch.object(controlador_fuego, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.repositorio.fuego_sectores.return_value = [
            {"sector": "critico", "nivel": 3, "estado": "mantenimiento", "fuego": 1,
             "fecha_hora": datetime(2026, 12, 9, 10, 0)},
        ]
        self.controlador = ControladorFuego(self.ventana, 3)
        self.controlador.sectores_con_fuego.connect(self.ventana.mostrar_fuego)
        # Primero se para el hilo y luego se recoge la basura; si no, PySide6 se puede caer
        self.addCleanup(gc.collect)
        self.addCleanup(self.controlador.parar)

    def test_cada_segundo(self):
        self.assertEqual(self.controlador.temporizador.interval(),
                         int(config.SEGUNDOS_REFRESCO_ALERTAS * 1000))

    def test_fuego_aunque_este_en_mantenimiento(self):
        self.controlador.iniciar()
        self.assertTrue(_esperar(lambda: not self.ventana.aviso_fuego.isHidden()))
        self.repositorio.fuego_sectores.assert_called_with(3)

    def test_sin_fuego_no_sale(self):
        self.repositorio.fuego_sectores.return_value[0]["fuego"] = 0
        recibidos = []
        self.controlador.sectores_con_fuego.connect(recibidos.append)
        self.controlador.iniciar()
        self.assertTrue(_esperar(lambda: recibidos))
        self.assertEqual(recibidos[0], [])
        self.assertTrue(self.ventana.aviso_fuego.isHidden())

    def test_sin_conexion(self):
        errores = []
        self.controlador.error_conexion.connect(lambda: errores.append(True))
        self.repositorio.fuego_sectores.side_effect = ErrorBaseDatos()
        self.controlador.iniciar()
        self.assertTrue(_esperar(lambda: errores))


if __name__ == "__main__":
    unittest.main()
