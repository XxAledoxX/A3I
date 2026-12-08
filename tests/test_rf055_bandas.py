"""RF-055: bandas de acción normal, restringida y prohibida.

Las de BD usan la BD de prueba (./db/reset_db.sh), se saltan si MariaDB no
está disponible y van en una transacción que se deshace al acabar. Las de la
vista no usan BD y van con Qt sin pantalla.

    python -m unittest -v tests.test_rf055_bandas
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from app.model import repositorio
from app.model.repositorio import ErrorRegla
from app.view.indicador_actuador import banda
from app.view.vista_actuadores import (
    MENSAJE_PROHIBIDA,
    MENSAJE_RESTRINGIDA,
    VistaActuadores,
    aviso,
)
from tests.bd import PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

# Bandas de db/017_actuadores.sql: (max_normal, max_restringida)
BANDAS = {"turbina": (70, 90), "bomba_agua": (80, 95), "humidificador": (60, 85)}
# Cada valor con la banda que le toca, justo en los límites
LIMITES = {
    "turbina": {70: "normal", 71: "restringida", 90: "restringida", 91: "prohibida"},
    "bomba_agua": {80: "normal", 81: "restringida", 95: "restringida", 96: "prohibida"},
    "humidificador": {60: "normal", 61: "restringida", 85: "restringida", 86: "prohibida"},
}
MENSAJES = {"restringida": MENSAJE_RESTRINGIDA, "prohibida": MENSAJE_PROHIBIDA}


def actuador(nombre: str, consigna: int = 20) -> dict:
    max_normal, max_restringida = BANDAS[nombre]
    return {"nombre": nombre, "sector": "cientifico", "posicion": 20, "consigna": consigna,
            "movimiento": "inmovil", "estado": "operativo", "velocidad": 5,
            "max_normal": max_normal, "max_restringida": max_restringida}


def _borrar(widget) -> None:
    widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


class PruebasBanda(unittest.TestCase):
    def test_limites(self):
        for nombre, valores in LIMITES.items():
            for valor, esperada in valores.items():
                with self.subTest(nombre=nombre, valor=valor):
                    self.assertEqual(banda(valor, *BANDAS[nombre]), esperada)

    def test_sin_bandas_todo_es_normal(self):
        for valor in (0, 50, 100):
            self.assertEqual(banda(valor, None, None), "normal")


class PruebasAviso(unittest.TestCase):
    def test_normal_con_cambio(self):
        self.assertEqual(aviso("normal", True), ("aviso", "Sin enviar"))

    def test_normal_sin_cambio(self):
        self.assertIsNone(aviso("normal", False))

    def test_restringida(self):
        for hay_cambio in (True, False):
            self.assertEqual(aviso("restringida", hay_cambio), ("aviso", "Restringida"))

    def test_prohibida(self):
        for hay_cambio in (True, False):
            self.assertEqual(aviso("prohibida", hay_cambio), ("alarma", "Prohibida"))


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasBD(PruebaConTransaccion):
    # La turbina es del sector crítico: solo la maneja el jefe de perfil
    QUIEN = {"turbina": "jefe_cien", "bomba_agua": "cientifico1",
             "humidificador": "cientifico1"}

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("cientifico1", "jefe_cien")}

    def _fijar(self, login: str, nombre: str, consigna: int) -> None:
        cuenta = self.cuentas[login]
        with mock.patch.object(repositorio, "_perfil_conectado", cuenta["perfil"]):
            repositorio.fijar_consigna(cuenta["id_usuario"], nombre, consigna)

    def _consigna(self, login: str, nombre: str) -> int:
        cuenta = self.cuentas[login]
        with mock.patch.object(repositorio, "_perfil_conectado", cuenta["perfil"]):
            filas = repositorio.estado_actuadores(cuenta["id_usuario"])
        return next(f["consigna"] for f in filas if f["nombre"] == nombre)

    def test_limites(self):
        for nombre, valores in LIMITES.items():
            login = self.QUIEN[nombre]
            for valor, esperada in valores.items():
                with self.subTest(nombre=nombre, valor=valor):
                    if esperada == "normal":
                        self._fijar(login, nombre, valor)
                        self.assertEqual(self._consigna(login, nombre), valor)
                    else:
                        with self.assertRaises(ErrorRegla) as error:
                            self._fijar(login, nombre, valor)
                        self.assertEqual(str(error.exception), MENSAJES[esperada])

    def test_jefe_tampoco_puede_la_prohibida(self):
        for nombre, valor in (("turbina", 91), ("bomba_agua", 96), ("humidificador", 86)):
            with self.subTest(nombre=nombre), self.assertRaises(ErrorRegla) as error:
                self._fijar("jefe_cien", nombre, valor)
            self.assertEqual(str(error.exception), MENSAJE_PROHIBIDA)


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, self.vista)
        self.vista.mostrar_actuadores([actuador("bomba_agua")])
        self.tarjeta = self.vista.tarjetas["bomba_agua"]
        self.pedidas = []
        self.vista.consigna_pedida.connect(lambda nombre, valor: self.pedidas.append((nombre, valor)))

    def _girar(self, valor: int) -> None:
        self.tarjeta.indicador.rueda.setValue(valor)

    def _enviar(self) -> mock.Mock:
        with mock.patch.object(self.vista, "confirmar", return_value=True) as confirmar:
            self.tarjeta.enviar.click()
        return confirmar

    def _aviso(self) -> tuple[str, str] | None:
        if self.tarjeta.aviso.isHidden():
            return None
        return self.tarjeta.aviso.property("estado"), self.tarjeta.aviso.text()

    def test_el_indicador_recibe_las_bandas(self):
        indicador = self.tarjeta.indicador
        self.assertEqual((indicador.max_normal, indicador.max_restringida), (80, 95))

    def test_aviso_de_cada_banda(self):
        for valor, esperado in ((20, None), (50, ("aviso", "Sin enviar")),
                                (81, ("aviso", "Restringida")), (96, ("alarma", "Prohibida"))):
            with self.subTest(valor=valor):
                self._girar(valor)
                self.assertEqual(self._aviso(), esperado)

    def test_enviar_fuera_de_la_normal_no_emite(self):
        for valor, mensaje in ((81, MENSAJE_RESTRINGIDA), (96, MENSAJE_PROHIBIDA)):
            with self.subTest(valor=valor):
                self._girar(valor)
                confirmar = self._enviar()
                confirmar.assert_not_called()
                self.assertEqual(self.pedidas, [])
                self.assertFalse(self.vista.mensaje.isHidden())
                self.assertEqual(self.vista.mensaje.text(), mensaje)

    def test_enviar_en_la_normal_como_antes(self):
        self._girar(50)
        confirmar = self._enviar()
        confirmar.assert_called_once_with("¿Poner la bomba de agua al 50 %?")
        self.assertEqual(self.pedidas, [("bomba_agua", 50)])
        self.assertTrue(self.vista.mensaje.isHidden())


if __name__ == "__main__":
    unittest.main()
