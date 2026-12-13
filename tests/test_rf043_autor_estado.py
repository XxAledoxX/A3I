"""RF-043 y RF-088: el registro apunta quién cambia el estado de un dispositivo,
y nunca un autor que no es.

Usan la BD de prueba (./db/reset_db.sh) y se saltan si MariaDB no está
disponible. Van en una transacción que se deshace al acabar. El registro se lee
con cientifico1: los científicos ven todos los cambios de estado (026).

    python -m unittest -v tests.test_rf043_autor_estado
"""

import unittest
from unittest import mock

from app.model import repositorio
from tests.bd import PruebaConTransaccion, hay_bd

ACCION = "cambiar_estado_dispositivo"


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasAutorEstado(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("cientifico1", "tech2")}
        # Solo cuentan las filas de esta prueba
        self.ultima = max((f["id_registro"] for f in self._consultar()), default=0)

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _consultar(self) -> list[dict]:
        with self._como("cientifico1"):
            return repositorio.consultar_registro(self._id("cientifico1"), accion=ACCION)

    def _nuevas(self) -> list[dict]:
        """Las filas de cambio de estado de esta prueba, de la más antigua a la más nueva."""
        return [f for f in reversed(self._consultar()) if f["id_registro"] > self.ultima]

    def _de(self, dispositivo: str) -> list[dict]:
        return [f for f in self._nuevas() if f["detalle"].startswith(f"{dispositivo}: ")]

    def _marcar_bomba(self) -> None:
        with self._como("cientifico1"):
            repositorio.marcar_a_revisar(self._id("cientifico1"), "bomba_agua", "Hace ruido")

    def _llama_ida_y_vuelta(self) -> None:
        with self._como("tech2"):
            repositorio.cambiar_estado_llama(self._id("tech2"), "detector_llama",
                                             "mantenimiento", "Cambio de sensor")
            repositorio.cambiar_estado_llama(self._id("tech2"), "detector_llama",
                                             "operativo", "Sensor nuevo")

    def test_marcar_a_revisar_con_su_autor(self):
        self._marcar_bomba()
        filas = self._de("bomba_agua")
        self.assertEqual([(f["login"], f["detalle"]) for f in filas],
                         [("cientifico1", "bomba_agua: operativo -> a_revisar")])

    def test_llama_ida_y_vuelta_con_su_autor(self):
        self._llama_ida_y_vuelta()
        filas = self._de("detector_llama")
        self.assertEqual([(f["login"], f["detalle"]) for f in filas],
                         [("tech2", "detector_llama: operativo -> mantenimiento"),
                          ("tech2", "detector_llama: mantenimiento -> operativo")])


if __name__ == "__main__":
    unittest.main()
