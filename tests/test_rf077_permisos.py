"""RF-077: permisos de un solo uso que caducan.

Usan la BD de prueba (./db/reset_db.sh) y se saltan si MariaDB no está
disponible. Van en una transacción que se deshace al acabar. Todo se hace
con usuarios de Seguridad, para que vaya por la misma conexión.

    python -m unittest -v tests.test_rf077_permisos
"""

import unittest
from datetime import timedelta
from unittest import mock

from app.model import repositorio
from app.model.repositorio import ErrorRegla
from tests.bd import PruebaConTransaccion, hay_bd

# Lo deja db/015_permisos.sql: aprobado hace dos horas y sin empezar
MOTIVO_CADUCADO = "Permiso de prueba sin empezar"
# También del 015: empezado hace dos horas y media y dura 30 minutos
MOTIVO_AGOTADO = "Permiso de prueba con el tiempo agotado"
COLUMNAS = {"id_solicitud", "tipo", "sector", "dispositivo", "fase", "fecha_inicio",
            "fecha_limite", "tiempo_agotado", "cuenta", "nivel"}


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasPermisos(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("seguridad1", "jefesector_seg", "subjefe_seg")}
        with self._como("seguridad1"):
            self.critico = next(s["id_sector"] for s in repositorio.sectores(self._id("seguridad1"))
                                if s["nombre"] == "critico")

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str, perfil: str | None = None):
        return mock.patch.object(repositorio, "_perfil_conectado",
                                 perfil or self.cuentas[login]["perfil"])

    def _pedir(self) -> int:
        with self._como("seguridad1"):
            return repositorio.crear_solicitud(self._id("seguridad1"), "acceso_sector", "normal",
                                               "Prueba", self.critico, 30, None)

    def _permiso(self) -> int:
        """Solicitud de seguridad1 al crítico, ya aprobada por subjefe_seg."""
        id_solicitud = self._pedir()
        with self._como("subjefe_seg"):
            repositorio.aprobar_solicitud(self._id("subjefe_seg"), id_solicitud)
        return id_solicitud

    def _activos(self, login: str = "seguridad1") -> dict[int, dict]:
        with self._como(login):
            return {f["id_solicitud"]: f for f in repositorio.mis_permisos_activos(self._id(login))}

    def _iniciar(self, id_solicitud: int, login: str = "seguridad1") -> None:
        with self._como(login):
            repositorio.iniciar_permiso(self._id(login), id_solicitud)

    def _cerrar(self, id_solicitud: int, justificacion: str = "Revisado el detector") -> None:
        with self._como("seguridad1"):
            repositorio.cerrar_permiso(self._id("seguridad1"), id_solicitud, justificacion)

    def _solicitud(self, id_solicitud: int) -> dict:
        with self._como("seguridad1"):
            filas = repositorio.mis_solicitudes(self._id("seguridad1"))
        return next(f for f in filas if f["id_solicitud"] == id_solicitud)

    def _de_prueba(self, motivo: str) -> int:
        with self._como("seguridad1"):
            filas = repositorio.mis_solicitudes(self._id("seguridad1"))
        return next(f["id_solicitud"] for f in filas if f["motivo"] == motivo)

    def _error(self, funcion, *args) -> str:
        with self.assertRaises(ErrorRegla) as error:
            funcion(*args)
        return str(error.exception)

    # El camino normal

    def test_aprobado_sale_en_activos(self):
        id_solicitud = self._permiso()
        fila = self._activos()[id_solicitud]
        self.assertEqual(set(fila), COLUMNAS)
        self.assertEqual((fila["fase"], fila["sector"]), ("autorizada", "critico"))
        self.assertIsNone(fila["fecha_inicio"])
        self.assertFalse(fila["tiempo_agotado"])
        # Hasta cuándo se puede empezar
        self.assertEqual(fila["fecha_limite"], self._solicitud(id_solicitud)["fecha_caducidad"])

    def test_iniciar(self):
        id_solicitud = self._permiso()
        self._iniciar(id_solicitud)
        fila = self._activos()[id_solicitud]
        self.assertEqual(fila["fase"], "ejecucion")
        # Una vez empezado dura duracion_min (30 min)
        self.assertEqual(fila["fecha_limite"] - fila["fecha_inicio"], timedelta(minutes=30))
        self.assertFalse(fila["tiempo_agotado"])
        self.assertEqual(self._solicitud(id_solicitud)["fase"], "ejecucion")

    def test_cerrar(self):
        id_solicitud = self._permiso()
        self._iniciar(id_solicitud)
        self._cerrar(id_solicitud)
        self.assertNotIn(id_solicitud, self._activos())
        fila = self._solicitud(id_solicitud)
        self.assertEqual((fila["estado"], fila["fase"]), ("aceptada", "cierre"))

    def test_pendientes_y_rechazadas_no_salen(self):
        pendiente = self._pedir()
        rechazada = self._pedir()
        with self._como("subjefe_seg"):
            repositorio.rechazar_solicitud(self._id("subjefe_seg"), rechazada)
        activos = self._activos()
        self.assertNotIn(pendiente, activos)
        self.assertNotIn(rechazada, activos)

    # Un solo uso

    def test_no_se_usa_dos_veces(self):
        id_solicitud = self._permiso()
        self._iniciar(id_solicitud)
        self.assertEqual(self._error(self._iniciar, id_solicitud), "El permiso ya se ha usado")

    def test_cerrado_no_se_vuelve_a_usar(self):
        id_solicitud = self._permiso()
        self._iniciar(id_solicitud)
        self._cerrar(id_solicitud)
        self.assertEqual(self._error(self._iniciar, id_solicitud), "El permiso ya se ha usado")

    # Caducidad

    def test_sin_empezar_caduca(self):
        id_solicitud = self._de_prueba(MOTIVO_CADUCADO)
        self.assertNotIn(id_solicitud, self._activos())
        self.assertEqual(self._error(self._iniciar, id_solicitud), "El permiso ha caducado")
        fila = self._solicitud(id_solicitud)
        self.assertEqual((fila["estado"], fila["fase"]), ("caducada", None))

    def test_tiempo_agotado_sigue_saliendo(self):
        id_solicitud = self._de_prueba(MOTIVO_AGOTADO)
        fila = self._activos()[id_solicitud]
        self.assertEqual(fila["fase"], "ejecucion")
        self.assertTrue(fila["tiempo_agotado"])

    def test_tiempo_agotado_se_cierra(self):
        id_solicitud = self._de_prueba(MOTIVO_AGOTADO)
        self._cerrar(id_solicitud)
        self.assertNotIn(id_solicitud, self._activos())
        self.assertEqual(self._solicitud(id_solicitud)["fase"], "cierre")

    # Lo que no se puede hacer

    def test_pendiente_no_se_inicia(self):
        id_solicitud = self._pedir()
        self.assertEqual(self._error(self._iniciar, id_solicitud), "La solicitud no está aceptada")

    def test_solo_lo_usa_quien_lo_pidio(self):
        id_solicitud = self._permiso()
        mensaje = self._error(self._iniciar, id_solicitud, "jefesector_seg")
        self.assertEqual(mensaje, "Solo puedes usar tus permisos")
        self.assertNotIn(id_solicitud, self._activos("jefesector_seg"))

    def test_cerrar_sin_iniciar(self):
        id_solicitud = self._permiso()
        self.assertEqual(self._error(self._cerrar, id_solicitud), "El permiso no está en ejecución")

    def test_cerrar_sin_justificacion(self):
        id_solicitud = self._permiso()
        self._iniciar(id_solicitud)
        self.assertEqual(self._error(self._cerrar, id_solicitud, "  "),
                         "La justificación es obligatoria")
        self.assertEqual(self._activos()[id_solicitud]["fase"], "ejecucion")

    def test_cierra_solo_quien_lo_usa(self):
        id_solicitud = self._permiso()
        self._iniciar(id_solicitud)
        with self._como("jefesector_seg"), self.assertRaises(ErrorRegla) as error:
            repositorio.cerrar_permiso(self._id("jefesector_seg"), id_solicitud, "Hecho")
        self.assertEqual(str(error.exception), "Solo puedes cerrar tus permisos")

    def test_usuario_de_bd_de_otro_perfil(self):
        id_solicitud = self._permiso()
        with self._como("seguridad1", "tech"):
            self.assertEqual(repositorio.mis_permisos_activos(self._id("seguridad1")), [])
            with self.assertRaises(ErrorRegla) as error:
                repositorio.iniciar_permiso(self._id("seguridad1"), id_solicitud)
        self.assertEqual(str(error.exception), "No autorizado")

    def test_login_no_puede_usar_permisos(self):
        with self.assertRaises(repositorio.ErrorBaseDatos):
            repositorio._ejecutar("CALL iniciar_permiso(%s, %s)", (self._id("seguridad1"), 1),
                                  repositorio._credenciales_login())


if __name__ == "__main__":
    unittest.main()
