"""RF-068 y RF-069: estado de la barrera, apertura con permiso y cierre libre.

Usan la BD de prueba (./db/reset_db.sh) y se saltan si MariaDB no está
disponible. Van en una transacción que se deshace al acabar. Todo se hace
con usuarios de Seguridad, para que vaya por la misma conexión.

    python -m unittest -v tests.test_rf069_barrera
"""

import unittest
from unittest import mock

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from tests.bd import PruebaConTransaccion, hay_bd

# Permisos que deja db/015_permisos.sql para seguridad1
MOTIVO_CADUCADO = "Permiso de prueba sin empezar"
MOTIVO_AGOTADO = "Permiso de prueba con el tiempo agotado"
COLUMNAS = {"id_solicitud", "solicitante", "login", "perfil", "sector", "fase", "fecha_limite"}


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasBarrera(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("seguridad1", "jefesector_seg", "subjefe_seg",
                                      "cientifico1")}
        with self._como("seguridad1"):
            self.critico = next(s["id_sector"] for s in repositorio.sectores(self._id("seguridad1"))
                                if s["nombre"] == "critico")

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _pedir(self) -> int:
        with self._como("seguridad1"):
            return repositorio.crear_solicitud(self._id("seguridad1"), "acceso_sector", "normal",
                                               "Paso al crítico", self.critico, 30, None)

    def _permiso(self) -> int:
        """Acceso de seguridad1 al crítico, aprobado por subjefe_seg."""
        id_solicitud = self._pedir()
        with self._como("subjefe_seg"):
            repositorio.aprobar_solicitud(self._id("subjefe_seg"), id_solicitud)
        return id_solicitud

    def _de_prueba(self, motivo: str) -> int:
        with self._como("seguridad1"):
            filas = repositorio.mis_solicitudes(self._id("seguridad1"))
        return next(f["id_solicitud"] for f in filas if f["motivo"] == motivo)

    def _abrir(self, id_solicitud: int, login: str = "jefesector_seg") -> None:
        with self._como(login):
            repositorio.abrir_barrera(self._id(login), id_solicitud)

    def _cerrar(self, login: str = "jefesector_seg") -> None:
        with self._como(login):
            repositorio.cerrar_barrera(self._id(login))

    def _accesos(self) -> dict[int, dict]:
        with self._como("jefesector_seg"):
            filas = repositorio.accesos_autorizados(self._id("jefesector_seg"))
        return {f["id_solicitud"]: f for f in filas}

    def _barrera(self) -> dict:
        with self._como("seguridad1"):
            filas = repositorio.estado_actuadores(self._id("seguridad1"))
        return next(f for f in filas if f["nombre"] == "barrera")

    def _error(self, funcion, *args) -> str:
        with self.assertRaises(ErrorRegla) as error:
            funcion(*args)
        return str(error.exception)

    def test_empieza_cerrada(self):
        barrera = self._barrera()
        self.assertEqual((barrera["consigna"], barrera["posicion"]), (0, 0))

    def test_accesos_solo_aprobados(self):
        pendiente = self._pedir()
        aprobado = self._permiso()
        accesos = self._accesos()
        self.assertIn(aprobado, accesos)
        self.assertNotIn(pendiente, accesos)
        self.assertEqual(set(accesos[aprobado]), COLUMNAS)
        self.assertEqual(accesos[aprobado]["login"], "seguridad1")

    def test_abrir_con_permiso(self):
        id_solicitud = self._permiso()
        self._abrir(id_solicitud)
        barrera = self._barrera()
        self.assertEqual(barrera["consigna"], 100)
        self.assertEqual(barrera["movimiento"], "en_movimiento")
        # La posición no cambia: la mueve el simulador
        self.assertEqual(barrera["posicion"], 0)
        self.assertNotIn(id_solicitud, self._accesos())

    def test_abrir_no_cambia_la_fase(self):
        id_solicitud = self._permiso()
        self._abrir(id_solicitud)
        with self._como("seguridad1"):
            activos = repositorio.mis_permisos_activos(self._id("seguridad1"))
        fila = next(f for f in activos if f["id_solicitud"] == id_solicitud)
        self.assertEqual(fila["fase"], "autorizada")

    def test_una_apertura_por_permiso(self):
        id_solicitud = self._permiso()
        self._abrir(id_solicitud)
        self._cerrar()
        self.assertEqual(self._error(self._abrir, id_solicitud),
                         "Este permiso ya ha abierto la barrera")

    def test_con_permiso_empezado(self):
        id_solicitud = self._permiso()
        with self._como("seguridad1"):
            repositorio.iniciar_permiso(self._id("seguridad1"), id_solicitud)
        self._abrir(id_solicitud)
        self.assertEqual(self._barrera()["consigna"], 100)

    def test_ya_abierta(self):
        self._abrir(self._permiso())
        otro = self._permiso()
        self.assertEqual(self._error(self._abrir, otro), "La barrera ya está abierta")
        # El permiso no se gasta
        self.assertIn(otro, self._accesos())

    def test_sin_permiso_aprobado(self):
        self.assertEqual(self._error(self._abrir, self._pedir()), "El permiso no está activo")

    def test_permiso_cerrado(self):
        id_solicitud = self._permiso()
        with self._como("seguridad1"):
            repositorio.iniciar_permiso(self._id("seguridad1"), id_solicitud)
            repositorio.cerrar_permiso(self._id("seguridad1"), id_solicitud, "Ya he salido")
        self.assertEqual(self._error(self._abrir, id_solicitud), "El permiso no está activo")

    def test_permiso_caducado(self):
        self.assertEqual(self._error(self._abrir, self._de_prueba(MOTIVO_CADUCADO)),
                         "El permiso ha caducado")

    def test_permiso_con_el_tiempo_agotado(self):
        id_solicitud = self._de_prueba(MOTIVO_AGOTADO)
        self.assertNotIn(id_solicitud, self._accesos())
        self.assertEqual(self._error(self._abrir, id_solicitud),
                         "El permiso ha agotado su tiempo")

    def test_solicitud_que_no_existe(self):
        self.assertEqual(self._error(self._abrir, 999999),
                         "Hace falta un permiso de acceso a un sector")

    def test_cerrar_es_libre(self):
        self._abrir(self._permiso())
        # seguridad1 es empleado de nivel 1 y cierra sin permiso
        self._cerrar("seguridad1")
        barrera = self._barrera()
        self.assertEqual(barrera["consigna"], 0)
        # El simulador no la ha movido: sigue en 0 y no tiene que moverse
        self.assertEqual(barrera["movimiento"], "inmovil")

    def test_ya_cerrada(self):
        self.assertEqual(self._error(self._cerrar), "La barrera ya está cerrada")

    def test_otro_perfil_no_abre(self):
        id_solicitud = self._permiso()
        # Con el id de un científico y la conexión de Seguridad
        with self._como("seguridad1"):
            with self.assertRaises(ErrorRegla) as error:
                repositorio.abrir_barrera(self._id("cientifico1"), id_solicitud)
        self.assertEqual(str(error.exception), "No autorizado")
        # Con su propio usuario de BD no tiene permiso para el procedimiento
        with self._como("cientifico1"):
            with self.assertRaises(ErrorBaseDatos):
                repositorio.abrir_barrera(self._id("cientifico1"), id_solicitud)
            with self.assertRaises(ErrorBaseDatos):
                repositorio.cerrar_barrera(self._id("cientifico1"))


if __name__ == "__main__":
    unittest.main()
