"""RF-088 y RF-089: las acciones quedan en el registro y cada perfil ve su parte.

Usan la BD de prueba (./db/reset_db.sh) y se saltan si MariaDB no está
disponible. Van en una transacción que se deshace al acabar. Las acciones se
hacen con Seguridad, que es quien maneja la barrera y la cámara.

    python -m unittest -v tests.test_rf089_consulta_registro
"""

import unittest
from datetime import datetime, timedelta
from unittest import mock

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from tests.bd import PruebaConTransaccion, hay_bd

COLUMNAS = {"id_registro", "fecha", "login", "perfil", "accion", "objeto", "id_objeto",
            "detalle"}


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasRegistro(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("seguridad1", "jefesector_seg", "subjefe_seg", "jefe_seg",
                                      "cientifico1", "tech1")}
        with self._como("seguridad1"):
            self.critico = next(s["id_sector"] for s in repositorio.sectores(self._id("seguridad1"))
                                if s["nombre"] == "critico")

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _consultar(self, quien: str, **filtros) -> list[dict]:
        with self._como(quien):
            return repositorio.consultar_registro(self._id(quien), **filtros)

    def _acciones(self, quien: str, **filtros) -> list[str]:
        return [f["accion"] for f in self._consultar(quien, **filtros)]

    def _ultimo(self, quien: str) -> int:
        """El último id que ve; lo confirmado por otras pruebas queda antes."""
        return max((f["id_registro"] for f in self._consultar(quien)), default=0)

    def _acciones_desde(self, quien: str, ultimo: int) -> list[str]:
        return [f["accion"] for f in self._consultar(quien) if f["id_registro"] > ultimo]

    def _abrir_y_cerrar(self) -> int:
        """seguridad1 pide acceso, subjefe_seg lo aprueba y jefesector_seg abre y cierra."""
        with self._como("seguridad1"):
            id_solicitud = repositorio.crear_solicitud(
                self._id("seguridad1"), "acceso_sector", "normal", "Paso", self.critico, 30, None)
        with self._como("subjefe_seg"):
            repositorio.aprobar_solicitud(self._id("subjefe_seg"), id_solicitud, "Adelante")
        with self._como("jefesector_seg"):
            repositorio.abrir_barrera(self._id("jefesector_seg"), id_solicitud)
            repositorio.cerrar_barrera(self._id("jefesector_seg"))
        return id_solicitud

    def test_columnas(self):
        self._abrir_y_cerrar()
        filas = self._consultar("jefe_seg")
        self.assertEqual(set(filas[0]), COLUMNAS)

    def test_quedan_las_acciones_con_su_autor(self):
        id_solicitud = self._abrir_y_cerrar()
        filas = [f for f in self._consultar("jefe_seg")
                 if f["objeto"] == "solicitud" and f["id_objeto"] == id_solicitud]
        hechas = {(f["accion"], f["login"]) for f in filas}
        self.assertEqual(hechas, {("crear_solicitud", "seguridad1"),
                                  ("aprobar_solicitud", "subjefe_seg"),
                                  ("abrir_barrera", "jefesector_seg")})
        self.assertIn("cerrar_barrera", self._acciones("jefe_seg"))

    def test_la_consulta_queda_apuntada(self):
        self._consultar("seguridad1", accion="abrir_barrera")
        # La primera es la consulta que se está haciendo ahora; la anterior va detrás
        fila = self._consultar("seguridad1", accion="consultar_registro")[1]
        self.assertEqual(fila["login"], "seguridad1")
        self.assertEqual(fila["detalle"], "acción abrir_barrera")

    def test_lo_mas_reciente_primero(self):
        self._abrir_y_cerrar()
        ids = [f["id_registro"] for f in self._consultar("jefe_seg")]
        self.assertEqual(ids, sorted(ids, reverse=True))

    def test_cientificos_no_ven_los_accesos(self):
        ultimo = self._ultimo("cientifico1")
        self._abrir_y_cerrar()
        acciones = set(self._acciones_desde("cientifico1", ultimo))
        self.assertFalse(acciones & {"abrir_barrera", "cerrar_barrera", "crear_solicitud",
                                     "aprobar_solicitud"})

    def test_tech_no_ve_los_accesos(self):
        ultimo = self._ultimo("tech1")
        self._abrir_y_cerrar()
        acciones = set(self._acciones_desde("tech1", ultimo))
        self.assertFalse(acciones & {"abrir_barrera", "cerrar_barrera", "aprobar_solicitud"})

    def test_cuentas_solo_jefes_de_seguridad(self):
        # tech_bloqueado y el resto de cuentas no son de Seguridad: se bloquea una de Tech
        for _ in range(5):
            repositorio.registrar_fallo("tech2", 5)
        self.assertIn("bloquear_cuenta", self._acciones("jefe_seg"))
        self.assertIn("bloquear_cuenta", self._acciones("subjefe_seg"))
        self.assertNotIn("bloquear_cuenta", self._acciones("seguridad1"))
        self.assertNotIn("bloquear_cuenta", self._acciones("cientifico1"))
        # Tech lo ve porque la acción es de una cuenta de su perfil
        self.assertIn("bloquear_cuenta", self._acciones("tech1"))

    def test_logins_fallidos_los_ve_seguridad(self):
        repositorio.registrar_fallo("cientifico1", 5)
        self.assertIn("login_fallido", self._acciones("seguridad1"))

    def test_filtro_por_usuario(self):
        self._abrir_y_cerrar()
        filas = self._consultar("jefe_seg", login="subjefe_seg")
        self.assertTrue(filas)
        self.assertEqual({f["login"] for f in filas}, {"subjefe_seg"})

    def test_filtro_por_accion(self):
        self._abrir_y_cerrar()
        self.assertEqual(set(self._acciones("jefe_seg", accion="abrir_barrera")),
                         {"abrir_barrera"})

    def test_filtro_por_fecha(self):
        self._abrir_y_cerrar()
        manana = datetime.now() + timedelta(days=1)
        self.assertEqual(self._consultar("jefe_seg", desde=manana), [])
        ayer = datetime.now() - timedelta(days=1)
        self.assertIn("abrir_barrera", self._acciones("jefe_seg", desde=ayer, hasta=manana))

    def test_fechas_al_reves(self):
        with self.assertRaises(ErrorRegla) as error:
            self._consultar("jefe_seg", desde=datetime.now(),
                            hasta=datetime.now() - timedelta(days=1))
        self.assertEqual(str(error.exception), "La fecha de inicio es posterior a la final")

    def test_con_el_usuario_de_bd_de_otro_perfil(self):
        with mock.patch.object(repositorio, "_perfil_conectado", "tech"):
            with self.assertRaises(ErrorRegla) as error:
                repositorio.consultar_registro(self._id("jefe_seg"))
        self.assertEqual(str(error.exception), "No autorizado")

    def test_login_no_consulta(self):
        with self.assertRaises(ErrorBaseDatos):
            repositorio._consultar_todos(
                "CALL a3i_auditoria.consultar_registro(%s, NULL, NULL, NULL, NULL)",
                (self._id("jefe_seg"),), repositorio._credenciales_login())


if __name__ == "__main__":
    unittest.main()
