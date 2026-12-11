"""RF-006: aviso de cuentas bloqueadas en la cabecera.

No usan BD: la ventana recibe avisos inventados con las columnas de
mis_notificaciones y el controlador se prueba con el repositorio simulado.
Lo de la BD está en test_rf006_notificacion.py.

    python -m unittest -v tests.test_rf006_aviso_app
"""

import gc
import os
import time
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from app.controller import controlador_avisos, controlador_login
from app.controller.controlador_avisos import ControladorAvisos
from app.controller.controlador_login import ControladorLogin
from app.model.repositorio import ErrorBaseDatos
from app.model.usuario import Usuario
from app.view.dialogo_avisos import DialogoAvisos
from app.view.ventana_principal import VentanaPrincipal

app = QApplication.instance() or QApplication([])


def aviso(id_notificacion: int, login: str = "tech1") -> dict:
    return {"id_notificacion": id_notificacion, "tipo": "bloqueo_cuenta",
            "fecha": datetime(2026, 12, 8, 10, 30), "nombre_afectado": "Daniel Ortega",
            "login_afectado": login}


def _esperar(condicion, segundos: float = 2) -> bool:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        app.processEvents()
        if condicion():
            return True
    return False


class PruebasCabecera(unittest.TestCase):
    def setUp(self):
        self.ventana = VentanaPrincipal("seguridad", "jefe_perfil")

    def test_oculto_al_empezar(self):
        self.assertTrue(self.ventana.aviso_cuentas.isHidden())

    def test_cuenta_los_avisos(self):
        self.ventana.mostrar_avisos([aviso(1)])
        self.assertFalse(self.ventana.aviso_cuentas.isHidden())
        self.assertEqual(self.ventana.aviso_cuentas.text(), "1 cuenta bloqueada")
        self.ventana.mostrar_avisos([aviso(1), aviso(2, "cientifico1")])
        self.assertEqual(self.ventana.aviso_cuentas.text(), "2 cuentas bloqueadas")

    def test_se_oculta_sin_avisos(self):
        self.ventana.mostrar_avisos([aviso(1)])
        self.ventana.mostrar_avisos([])
        self.assertTrue(self.ventana.aviso_cuentas.isHidden())


class PruebasDialogo(unittest.TestCase):
    def setUp(self):
        self.dialogo = DialogoAvisos(None, [aviso(1), aviso(2, "cientifico1")])
        self.marcados = []
        self.dialogo.marcar_pedido.connect(self.marcados.append)

    def _botones(self) -> list[QPushButton]:
        return [b for b in self.dialogo.findChildren(QPushButton)
                if b.text() == "Marcar como leído"]

    def test_una_fila_por_aviso(self):
        textos = [e.text() for e in self.dialogo.findChildren(QLabel)]
        self.assertIn("Cuenta bloqueada: Daniel Ortega (tech1) · 08/12/2026 10:30", textos)
        self.assertEqual(len(self._botones()), 2)
        self.assertTrue(self.dialogo.vacio.isHidden())

    def test_marcar_emite_el_id_y_quita_la_fila(self):
        self._botones()[1].click()
        self.assertEqual(self.marcados, [2])
        self.assertEqual(set(self.dialogo.filas), {1})

    def test_sin_filas_dice_que_no_hay(self):
        for boton in self._botones():
            boton.click()
        self.assertEqual(self.marcados, [1, 2])
        self.assertFalse(self.dialogo.vacio.isHidden())


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.ventana = VentanaPrincipal("seguridad", "jefe_perfil")
        self.repositorio = mock.patch.object(controlador_avisos, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.repositorio.mis_notificaciones.return_value = [aviso(1)]
        self.controlador = ControladorAvisos(self.ventana, 9)
        self.controlador.avisos.connect(self.ventana.mostrar_avisos)
        # Primero se para el hilo y luego se recoge la basura; si no, PySide6 se puede caer
        self.addCleanup(gc.collect)
        self.addCleanup(self.controlador.parar)

    def test_pide_los_avisos_del_usuario(self):
        self.controlador.iniciar()
        self.assertTrue(_esperar(lambda: not self.ventana.aviso_cuentas.isHidden()))
        self.repositorio.mis_notificaciones.assert_called_with(9)

    def test_marcar_leido_y_recargar(self):
        self.controlador.iniciar()
        _esperar(lambda: not self.ventana.aviso_cuentas.isHidden())
        self.repositorio.mis_notificaciones.return_value = []
        self.controlador.marcar_leido(1)
        self.repositorio.marcar_notificacion_leida.assert_called_with(9, 1)
        self.assertTrue(_esperar(lambda: self.ventana.aviso_cuentas.isHidden()))

    def test_sin_conexion(self):
        errores = []
        self.controlador.error_conexion.connect(lambda: errores.append(True))
        self.repositorio.mis_notificaciones.side_effect = ErrorBaseDatos()
        self.controlador.iniciar()
        self.assertTrue(_esperar(lambda: errores))

    def test_error_al_marcar(self):
        errores = []
        self.controlador.error_conexion.connect(lambda: errores.append(True))
        self.repositorio.marcar_notificacion_leida.side_effect = ErrorBaseDatos()
        self.controlador.marcar_leido(1)
        self.assertEqual(errores, [True])


class PruebasQuienRecibe(unittest.TestCase):
    """Solo los jefes y subjefes de perfil reciben avisos (trigger del 012)."""

    def _sesion(self, rango: str) -> tuple[ControladorLogin, mock.MagicMock]:
        login = ControladorLogin()
        login.ventana_principal = VentanaPrincipal("seguridad", rango)
        usuario = Usuario(3, "Prueba", "prueba", "seguridad", 4, rango)
        with mock.patch.object(controlador_login, "ControladorAvisos") as clase:
            login.iniciar_avisos(usuario)
        return login, clase

    def test_jefes_y_subjefes_de_perfil(self):
        for rango in ("jefe_perfil", "subjefe_perfil"):
            with self.subTest(rango=rango):
                login, clase = self._sesion(rango)
                clase.assert_called_once_with(login.ventana_principal, 3)
                clase.return_value.iniciar.assert_called_once()

    def test_el_resto_no(self):
        for rango in ("empleado", "jefe_sector", "subjefe_sector"):
            with self.subTest(rango=rango):
                login, clase = self._sesion(rango)
                clase.assert_not_called()
                self.assertIsNone(login.controlador_avisos)


if __name__ == "__main__":
    unittest.main()
