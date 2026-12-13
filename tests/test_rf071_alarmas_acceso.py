"""RF-071: alarmas de acceso (intentos denegados) y marcarlas como atendidas.

Usan la BD de prueba (./db/reset_db.sh) y se saltan si MariaDB no está
disponible. Van en una transacción que se deshace al acabar. Las de cámara
caída y barrera en fallo las crea un trigger al cambiar el estado del equipo,
que los usuarios de la app no pueden hacer: están en tests/sql/pruebas_027.sql.

    python -m unittest -v tests.test_rf071_alarmas_acceso
"""

import unittest
from unittest import mock

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from tests.bd import PruebaConTransaccion, hay_bd

MOTIVO_CADUCADO = "Permiso de prueba sin empezar"
COLUMNAS = {"id_alarma", "tipo", "prioridad", "dispositivo", "sector", "usuario", "detalle",
            "fecha", "atendida_por", "fecha_atendida"}


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasAlarmasAcceso(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("seguridad1", "subjefe_seg", "jefesector_seg", "jefe_seg",
                                      "cientifico1")}
        with self._como("seguridad1"):
            self.critico = next(s["id_sector"] for s in repositorio.sectores(self._id("seguridad1"))
                                if s["nombre"] == "critico")
        self.antes = {a["id_alarma"] for a in self._alarmas()}

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _alarmas(self, quien: str = "jefe_seg") -> list[dict]:
        with self._como(quien):
            return repositorio.alarmas_acceso(self._id(quien))

    def _nuevas(self) -> list[dict]:
        return [a for a in self._alarmas() if a["id_alarma"] not in self.antes]

    def _permiso(self) -> int:
        with self._como("seguridad1"):
            id_solicitud = repositorio.crear_solicitud(
                self._id("seguridad1"), "acceso_sector", "normal", "Paso", self.critico, 30, None)
        with self._como("subjefe_seg"):
            repositorio.aprobar_solicitud(self._id("subjefe_seg"), id_solicitud)
        return id_solicitud

    def _abrir(self, id_solicitud: int) -> str | None:
        """Intenta abrir; devuelve el mensaje si se rechaza."""
        try:
            with self._como("jefesector_seg"):
                repositorio.abrir_barrera(self._id("jefesector_seg"), id_solicitud)
        except ErrorRegla as error:
            return str(error)
        return None

    def _denegar(self) -> dict:
        """Un intento con un permiso que no existe; devuelve la alarma."""
        self.assertEqual(self._abrir(999999), "Hace falta un permiso de acceso a un sector")
        return self._nuevas()[0]

    def _atender(self, id_alarma: int, quien: str = "jefe_seg") -> None:
        with self._como(quien):
            repositorio.atender_alarma_acceso(self._id(quien), id_alarma)

    def test_permiso_valido_no_da_alarma(self):
        self.assertIsNone(self._abrir(self._permiso()))
        self.assertEqual(self._nuevas(), [])

    def test_permiso_ya_usado(self):
        id_solicitud = self._permiso()
        self._abrir(id_solicitud)
        with self._como("jefesector_seg"):
            repositorio.cerrar_barrera(self._id("jefesector_seg"))
        self.assertEqual(self._abrir(id_solicitud), "Este permiso ya ha abierto la barrera")
        alarma = self._nuevas()[0]
        self.assertEqual(set(alarma), COLUMNAS)
        self.assertEqual((alarma["tipo"], alarma["prioridad"]), ("acceso_denegado", "media"))
        self.assertEqual((alarma["dispositivo"], alarma["sector"]), ("barrera", "general"))
        self.assertEqual(alarma["usuario"], "jefesector_seg")
        self.assertEqual(alarma["detalle"], "Este permiso ya ha abierto la barrera")
        self.assertIsNone(alarma["atendida_por"])

    def test_permiso_caducado(self):
        with self._como("seguridad1"):
            filas = repositorio.mis_solicitudes(self._id("seguridad1"))
        caducado = next(f["id_solicitud"] for f in filas if f["motivo"] == MOTIVO_CADUCADO)
        self.assertEqual(self._abrir(caducado), "El permiso ha caducado")
        self.assertEqual(self._nuevas()[0]["detalle"], "El permiso ha caducado")

    def test_barrera_ya_abierta_no_es_intento_denegado(self):
        self._abrir(self._permiso())
        self.assertEqual(self._abrir(self._permiso()), "La barrera ya está abierta")
        self.assertEqual(self._nuevas(), [])

    def test_cada_intento_cuenta(self):
        self._denegar()
        self._denegar()
        self.assertEqual(len(self._nuevas()), 2)

    def test_atender(self):
        alarma = self._denegar()
        self._atender(alarma["id_alarma"])
        atendida = next(a for a in self._alarmas() if a["id_alarma"] == alarma["id_alarma"])
        self.assertEqual(atendida["atendida_por"], "jefe_seg")
        self.assertIsNotNone(atendida["fecha_atendida"])

    def test_sin_atender_primero(self):
        primera = self._denegar()
        segunda = self._denegar()
        self._atender(segunda["id_alarma"])
        ids = [a["id_alarma"] for a in self._nuevas()]
        self.assertEqual(ids, [primera["id_alarma"], segunda["id_alarma"]])

    def test_atender_dos_veces(self):
        alarma = self._denegar()
        self._atender(alarma["id_alarma"])
        with self.assertRaises(ErrorRegla) as error:
            self._atender(alarma["id_alarma"], "seguridad1")
        self.assertEqual(str(error.exception), "La alarma ya está atendida")

    def test_alarma_que_no_existe(self):
        with self.assertRaises(ErrorRegla) as error:
            self._atender(999999)
        self.assertEqual(str(error.exception), "Alarma no válida")

    def test_queda_en_el_registro(self):
        alarma = self._denegar()
        self._atender(alarma["id_alarma"], "seguridad1")
        with self._como("jefe_seg"):
            filas = repositorio.consultar_registro(self._id("jefe_seg"))
        hechas = {(f["accion"], f["login"]) for f in filas
                  if f["objeto"] == "alarma_acceso" and f["id_objeto"] == alarma["id_alarma"]}
        self.assertEqual(hechas, {("alarma_acceso", "jefesector_seg"),
                                  ("atender_alarma_acceso", "seguridad1")})

    def test_solo_seguridad(self):
        # Con la conexión de Seguridad y el id de un científico
        with self._como("seguridad1"):
            with self.assertRaises(ErrorRegla):
                repositorio.alarmas_acceso(self._id("cientifico1"))
        # Con su usuario de BD no puede ejecutar los procedimientos
        with self._como("cientifico1"):
            with self.assertRaises(ErrorBaseDatos):
                repositorio.alarmas_acceso(self._id("cientifico1"))
            with self.assertRaises(ErrorBaseDatos):
                repositorio.atender_alarma_acceso(self._id("cientifico1"), 1)


if __name__ == "__main__":
    unittest.main()
