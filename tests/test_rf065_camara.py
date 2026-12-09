"""RF-063 y RF-065: estado, orientación y zoom de la cámara.

Usan la BD de prueba (./db/reset_db.sh) y se saltan si MariaDB no está
disponible. Van en una transacción que se deshace al acabar.

    python -m unittest -v tests.test_rf065_camara
"""

import unittest
from unittest import mock

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from tests.bd import PruebaConTransaccion, hay_bd


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasCamara(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("seguridad1", "cientifico1")}

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _estado(self) -> dict | None:
        with self._como("seguridad1"):
            return repositorio.estado_camara(self._id("seguridad1"))

    def _mover(self, giro: int, inclinacion: int, zoom: int) -> None:
        with self._como("seguridad1"):
            repositorio.mover_camara(self._id("seguridad1"), giro, inclinacion, zoom)

    def test_estado(self):
        # No se mira la orientación inicial: probando en la app se cambia y se queda
        estado = self._estado()
        self.assertEqual(set(estado), {"nombre", "estado", "giro", "inclinacion", "zoom",
                                       "fecha_cambio"})
        self.assertEqual(estado["nombre"], "camara")
        self.assertTrue(-90 <= estado["giro"] <= 90)
        self.assertTrue(-30 <= estado["inclinacion"] <= 30)
        self.assertTrue(1 <= estado["zoom"] <= 4)

    def test_mover(self):
        self._mover(-45, 20, 3)
        estado = self._estado()
        self.assertEqual((estado["giro"], estado["inclinacion"], estado["zoom"]), (-45, 20, 3))
        self.assertIsNotNone(estado["fecha_cambio"])

    def test_limites_incluidos(self):
        self._mover(90, -30, 4)
        self._mover(-90, 30, 1)
        estado = self._estado()
        self.assertEqual((estado["giro"], estado["inclinacion"], estado["zoom"]), (-90, 30, 1))

    def test_fuera_de_rango(self):
        casos = [
            ((91, 0, 1), "El giro tiene que estar entre -90 y 90"),
            ((-91, 0, 1), "El giro tiene que estar entre -90 y 90"),
            ((0, 31, 1), "La inclinación tiene que estar entre -30 y 30"),
            ((0, -31, 1), "La inclinación tiene que estar entre -30 y 30"),
            ((0, 0, 0), "El zoom tiene que estar entre 1 y 4"),
            ((0, 0, 5), "El zoom tiene que estar entre 1 y 4"),
        ]
        for valores, mensaje in casos:
            with self.subTest(valores=valores):
                with self.assertRaises(ErrorRegla) as error:
                    self._mover(*valores)
                self.assertEqual(str(error.exception), mensaje)
        self.assertEqual(self._estado()["giro"], 0)

    def test_otro_perfil(self):
        # Con la conexión de Seguridad y el id de un científico, ni ve ni mueve
        with self._como("seguridad1"):
            self.assertIsNone(repositorio.estado_camara(self._id("cientifico1")))
            with self.assertRaises(ErrorRegla):
                repositorio.mover_camara(self._id("cientifico1"), 10, 0, 1)
        # Con su usuario de BD no puede ejecutar los procedimientos
        with self._como("cientifico1"):
            with self.assertRaises(ErrorBaseDatos):
                repositorio.estado_camara(self._id("cientifico1"))
            with self.assertRaises(ErrorBaseDatos):
                repositorio.mover_camara(self._id("cientifico1"), 10, 0, 1)


if __name__ == "__main__":
    unittest.main()
