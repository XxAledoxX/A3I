"""RF-041: pruebas de alertas y alarmas de principio a fin.

Los límites del aviso van en una transacción que se deshace. Las de pantalla
usan la BD de verdad, la vista y el controlador de alertas, sin el hilo: como
en las de RF-040, confirman los cambios y al acabar dejan la alerta resuelta.

    python -m unittest -v tests.test_rf041_alertas
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QInputDialog

from app import config
from app.controller.controlador_alertas import ControladorAlertas, _pedir_alertas
from app.model import repositorio
from app.view.vista_alertas import (
    COLUMNAS,
    SIGUE_FUERA,
    SOLO_ENCARGADO,
    SOLO_JEFES,
    VistaAlertas,
)
from tests.bd import LOGINS_PRUEBA, PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

JEFE, OTRO_JEFE, EMPLEADO = "jefesector_cien", "jefe_cien", "cientifico1"
MALO, AVISO, NORMAL = 5.0, 8.5, 11.0


@unittest.skipUnless(hay_bd() and config.DB_PASSWORD_SIMULADOR, "Sin BD o sin a3i_simulador")
class PruebasLimites(PruebaConTransaccion):
    """Aviso a menos del 10 % del ancho del rango; alarma fuera del rango."""

    def setUp(self):
        super().setUp()
        self.ids = {v["nombre"]: v["id_variable"] for v in repositorio.variables_simulador()}
        self.jefe = repositorio.buscar_por_login("jefe_cien")

    def _estado(self, variable: str, valor: float) -> str:
        repositorio.insertar_lectura(self.ids[variable], valor)
        with mock.patch.object(repositorio, "_perfil_conectado", "cientificos"):
            lecturas = repositorio.ultimas_lecturas(self.jefe["id_usuario"])
        return next(l["estado"] for l in lecturas if l["variable"] == variable)

    def test_limites(self):
        # Caudal 8-15 (margen 0,7) y temperatura interior 40-70 (margen 3)
        casos = {
            "caudal": [(7.99, "alarma"), (8.0, "aviso"), (8.69, "aviso"), (8.7, "normal"),
                       (14.3, "normal"), (14.31, "aviso"), (15.0, "aviso"), (15.01, "alarma")],
            "temperatura_interior": [(39.99, "alarma"), (42.99, "aviso"), (43.0, "normal"),
                                     (67.0, "normal"), (67.01, "aviso"), (70.01, "alarma")],
        }
        for variable, valores in casos.items():
            for valor, esperado in valores:
                with self.subTest(variable=variable, valor=valor):
                    self.assertEqual(self._estado(variable, valor), esperado)


@unittest.skipUnless(hay_bd() and config.DB_PASSWORD_SIMULADOR, "Sin BD o sin a3i_simulador")
class PruebasPantalla(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cuentas = {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}
        cls.id_caudal = next(v["id_variable"] for v in repositorio.variables_simulador()
                             if v["nombre"] == "caudal")

    def setUp(self):
        self.pantallas = {}
        self.alarmas = {}

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _pantalla(self, login: str) -> VistaAlertas:
        """La pantalla de «Avisos y alarmas» de ese usuario, sin el hilo de refresco."""
        if login not in self.pantallas:
            vista = VistaAlertas("Avisos y alarmas")
            controlador = ControladorAlertas(vista, self.cuentas[login]["id_usuario"])
            controlador.refrescar = lambda: None
            self.alarmas[login] = []
            controlador.alarmas_activas.connect(self.alarmas[login].append)
            self.pantallas[login] = (vista, controlador)
        return self.pantallas[login][0]

    def _ver(self, login: str) -> VistaAlertas:
        """Refresca la pantalla como lo haría el hilo, con lo que hay ahora en la BD."""
        vista = self._pantalla(login)
        controlador = self.pantallas[login][1]
        with self._como(login):
            controlador._mostrar(*_pedir_alertas(controlador.consulta))
        return vista

    def _pulsar(self, login: str, id_alerta: int, boton: str, **dialogos) -> str:
        """Elige la alerta, pulsa el botón con los diálogos simulados y devuelve el mensaje."""
        vista = self._ver(login)
        vista.seleccionar(id_alerta)
        with self._como(login), \
                mock.patch.object(vista, "confirmar", return_value=True), \
                mock.patch.object(vista, "pedir_texto", return_value=dialogos.get("texto")), \
                mock.patch.object(QInputDialog, "getItem",
                                  return_value=(dialogos.get("encargado"), True)):
            vista.botones[boton].click()
        return vista.mensaje.text()

    def _columna(self, login: str, id_alerta: int) -> str | None:
        vista = self._ver(login)
        tarjeta = vista.tarjetas.get(id_alerta)
        for (nombre, _), columna in zip(COLUMNAS, vista.columnas):
            if tarjeta is not None and columna.indexOf(tarjeta) >= 0:
                return nombre
        return None

    def _botones(self, login: str, id_alerta: int) -> dict[str, str | None]:
        """Botones que se ven con la alerta elegida y por qué están apagados (None si no)."""
        vista = self._ver(login)
        vista.seleccionar(id_alerta)
        return {texto: (None if boton.isEnabled() else boton.toolTip())
                for texto, boton in vista.botones.items() if not boton.isHidden()}

    def _activa(self) -> dict | None:
        with self._como(JEFE):
            alertas = repositorio.alertas_usuario(self.cuentas[JEFE]["id_usuario"], 1)
        return next((a for a in alertas
                     if a["variable"] == "caudal" and a["estado"] != "resuelta"), None)

    def _lectura(self, valor: float) -> None:
        repositorio.insertar_lectura(self.id_caudal, valor)

    def _nueva(self, valor: float = MALO) -> int:
        if self._activa():
            self._cerrar()
        self._lectura(valor)
        self.addCleanup(self._cerrar)
        return self._activa()["id_alerta"]

    def _cerrar(self) -> None:
        """Lleva la alerta del caudal hasta resuelta, para no dejar nada abierto."""
        alerta = self._activa()
        if alerta is None:
            return
        id_alerta, id_empleado = alerta["id_alerta"], self.cuentas[EMPLEADO]["id_usuario"]
        if alerta["estado"] == "pendiente":
            with self._como(JEFE):
                repositorio.asignar_alerta(self.cuentas[JEFE]["id_usuario"], id_alerta, id_empleado)
            alerta = self._activa()
        if alerta["estado"] == "en_curso":
            encargado = next(l for l, c in self.cuentas.items() if c["nombre"] == alerta["encargado"])
            with self._como(encargado):
                repositorio.terminar_alerta(self.cuentas[encargado]["id_usuario"], id_alerta)
        self._lectura(NORMAL)
        with self._como(JEFE):
            repositorio.resolver_alerta(self.cuentas[JEFE]["id_usuario"], id_alerta)

    def test_recorrido_en_pantalla(self):
        id_alerta = self._nueva()
        self.assertEqual(self._columna(JEFE, id_alerta), "To do")
        self.assertIn("caudal", self.alarmas[JEFE][-1])
        # El empleado la ve, pero no puede asignarla
        self.assertEqual(self._columna(EMPLEADO, id_alerta), "To do")
        self.assertIsNotNone(self._botones(EMPLEADO, id_alerta)["Asignar"])

        mensaje = self._pulsar(JEFE, id_alerta, "Asignar",
                               encargado=self.cuentas[EMPLEADO]["nombre"])
        self.assertEqual(mensaje, "Alerta asignada.")
        self.assertEqual(self._columna(JEFE, id_alerta), "Doing")
        self.assertEqual(self._botones(JEFE, id_alerta)["Terminada"], SOLO_ENCARGADO)

        self.assertIsNone(self._botones(EMPLEADO, id_alerta)["Terminada"])
        self.assertEqual(self._pulsar(EMPLEADO, id_alerta, "Terminada"),
                         "Alerta terminada: queda por revisar.")

        # Sigue fuera de rango: no se puede resolver
        self.assertEqual(self._botones(JEFE, id_alerta),
                         {"Resolver": SIGUE_FUERA, "Devolver": None})
        self.assertEqual(self._botones(EMPLEADO, id_alerta),
                         {"Resolver": SOLO_JEFES, "Devolver": SOLO_JEFES})
        self._lectura(NORMAL)
        self.assertIsNone(self._botones(JEFE, id_alerta)["Resolver"])
        self.assertEqual(self._pulsar(JEFE, id_alerta, "Resolver"), "Alerta resuelta.")

        self.assertEqual(self._columna(JEFE, id_alerta), "Done")
        self.assertNotIn("caudal", self.alarmas[JEFE][-1])
        self.assertIn(f"Resuelta por {self.cuentas[JEFE]['nombre']}",
                      self._ver(EMPLEADO).texto_alerta(
                          next(a for a in self._ver(EMPLEADO).alertas
                               if a["id_alerta"] == id_alerta)))

    def test_devolver_llega_al_encargado(self):
        id_alerta = self._nueva()
        self._pulsar(JEFE, id_alerta, "Asignar", encargado=self.cuentas[EMPLEADO]["nombre"])
        self._pulsar(EMPLEADO, id_alerta, "Terminada")
        self.assertEqual(self._pulsar(JEFE, id_alerta, "Devolver", texto=" Falta el informe "),
                         "Alerta devuelta al encargado.")
        vista = self._ver(EMPLEADO)
        vista.seleccionar(id_alerta)
        self.assertIn("Devuelta: Falta el informe", vista.texto_detalle.text())
        self.assertEqual(self._columna(EMPLEADO, id_alerta), "Doing")
        self.assertIsNone(self._botones(EMPLEADO, id_alerta)["Terminada"])

    def test_dos_jefes_a_la_vez(self):
        id_alerta = self._nueva()
        # Los dos tienen la alerta pendiente en pantalla
        self._ver(JEFE)
        self._ver(OTRO_JEFE)
        self._pulsar(OTRO_JEFE, id_alerta, "Asignar", encargado=self.cuentas[EMPLEADO]["nombre"])
        # El primero pulsa con la pantalla vieja, que aún la tiene pendiente
        vista = self._pantalla(JEFE)
        vista.seleccionar(id_alerta)
        with self._como(JEFE), mock.patch.object(
                QInputDialog, "getItem", return_value=(self.cuentas[EMPLEADO]["nombre"], True)):
            vista.botones["Asignar"].click()
        self.assertEqual(vista.mensaje.text(), "Solo se asignan las pendientes")
        self.assertEqual(self._activa()["encargado"], self.cuentas[EMPLEADO]["nombre"])

    def test_aviso_que_sube_a_alarma(self):
        id_alerta = self._nueva(AVISO)
        self._ver(JEFE)
        self.assertEqual(self._activa()["tipo"], "aviso")
        self.assertNotIn("caudal", self.alarmas[JEFE][-1])
        self._lectura(MALO)
        self._ver(JEFE)
        self.assertEqual((self._activa()["id_alerta"], self._activa()["tipo"]), (id_alerta, "alarma"))
        self.assertIn("caudal", self.alarmas[JEFE][-1])

    def test_despues_de_resolver_sale_otra(self):
        primera = self._nueva()
        self._cerrar()
        segunda = self._nueva()
        self.assertNotEqual(primera, segunda)
        self.assertEqual(self._columna(JEFE, primera), "Done")
        self.assertEqual(self._columna(JEFE, segunda), "To do")


if __name__ == "__main__":
    unittest.main()
