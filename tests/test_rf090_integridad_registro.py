"""RF-090: integridad del registro de auditoría.

Junto con estas, cubren RF-090:
  - tests/test_rf087_auditoria.py: ningún usuario de la app lee, escribe, cambia
    o borra el registro, ni borra la BD.
  - tests/sql/pruebas_024.sql (root): UPDATE y DELETE fallan también con root.
  - tests/sql/pruebas_025.sql (root): cada acción deja su fila con su autor y el
    movimiento del simulador no se apunta.
Estas comprueban que nadie se salta los triggers y que el registro dice lo que
pasó: una fila por acción, nada si la acción se rechaza y nada por las lecturas.

Usan la BD de prueba (./db/reset_db.sh) y se saltan si MariaDB no está
disponible. Van en una transacción que se deshace al acabar.

    python -m unittest -v tests.test_rf090_integridad_registro
"""

import unittest
from unittest import mock

from app import config
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from tests.bd import PruebaConTransaccion, hay_bd


def _usuarios_app() -> list[tuple[str, str]]:
    return [repositorio._credenciales_login(), *config.USUARIOS_PERFIL.values(),
            repositorio._credenciales_simulador()]


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasSinAtajos(PruebaConTransaccion):
    """Lo único que escribe en el registro son los triggers y la consulta."""

    def test_nadie_llama_a_apuntar(self):
        for credenciales in _usuarios_app():
            with self.subTest(usuario=credenciales[0]):
                with self.assertRaises(ErrorBaseDatos):
                    repositorio._ejecutar(
                        "CALL a3i_auditoria.apuntar(%s, %s, NULL, NULL, NULL)",
                        (1, "accion_falsa"), credenciales)

    def test_nadie_quita_los_triggers(self):
        sentencias = [
            "DROP TRIGGER a3i.registrar_consigna",
            "DROP TRIGGER a3i.autor_estado_dispositivo",
            "DROP TRIGGER a3i_auditoria.registro_sin_cambios",
            "TRUNCATE TABLE a3i_auditoria.registro",
            "ALTER TABLE a3i_auditoria.registro DROP COLUMN detalle",
            "DROP PROCEDURE a3i_auditoria.apuntar",
        ]
        for credenciales in _usuarios_app():
            for sentencia in sentencias:
                with self.subTest(usuario=credenciales[0], sentencia=sentencia):
                    with self.assertRaises(ErrorBaseDatos):
                        repositorio._ejecutar(sentencia, (), credenciales)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasFidelidad(PruebaConTransaccion):
    """El registro apunta lo que pasa, una vez, y nada de lo que no pasa."""

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("seguridad1", "subjefe_seg", "jefesector_seg", "jefe_seg",
                                      "jefe_cien")}
        with self._como("seguridad1"):
            self.critico = next(s["id_sector"] for s in repositorio.sectores(self._id("seguridad1"))
                                if s["nombre"] == "critico")

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _registro(self, quien: str = "jefe_seg") -> list[dict]:
        """Lo que ve quien, sin las propias consultas al registro."""
        with self._como(quien):
            filas = repositorio.consultar_registro(self._id(quien))
        return [f for f in filas if f["accion"] != "consultar_registro"]

    def _ultimo(self, quien: str = "jefe_seg") -> int:
        """El último id que ve; lo confirmado por otras pruebas queda antes."""
        with self._como(quien):
            filas = repositorio.consultar_registro(self._id(quien))
        return max((f["id_registro"] for f in filas), default=0)

    def _nuevas(self, ultimo: int, quien: str = "jefe_seg") -> list[dict]:
        """Las filas posteriores a ultimo, sin las consultas al registro."""
        return [f for f in self._registro(quien) if f["id_registro"] > ultimo]

    def _permiso(self) -> int:
        with self._como("seguridad1"):
            id_solicitud = repositorio.crear_solicitud(
                self._id("seguridad1"), "acceso_sector", "normal", "Paso", self.critico, 30, None)
        with self._como("subjefe_seg"):
            repositorio.aprobar_solicitud(self._id("subjefe_seg"), id_solicitud)
        return id_solicitud

    def _abrir(self, id_solicitud: int) -> None:
        with self._como("jefesector_seg"):
            repositorio.abrir_barrera(self._id("jefesector_seg"), id_solicitud)

    def _cerrar(self) -> None:
        with self._como("jefesector_seg"):
            repositorio.cerrar_barrera(self._id("jefesector_seg"))

    def _de(self, accion: str, id_objeto: int | None = None) -> list[dict]:
        return [f for f in self._registro() if f["accion"] == accion
                and (id_objeto is None or f["id_objeto"] == id_objeto)]

    def test_una_fila_por_accion(self):
        id_solicitud = self._permiso()
        # Así los permisos vencidos del 015 caducan ahora y no al abrir
        with self._como("jefesector_seg"):
            repositorio.accesos_autorizados(self._id("jefesector_seg"))
        ultimo = self._ultimo()
        self._abrir(id_solicitud)
        nuevas = self._nuevas(ultimo)
        # Abrir cambia la solicitud y el actuador, pero es una sola acción
        self.assertEqual([f["accion"] for f in nuevas], ["abrir_barrera"])
        self.assertEqual(nuevas[0]["id_objeto"], id_solicitud)

    def test_accion_rechazada_no_deja_rastro(self):
        id_solicitud = self._permiso()
        self._abrir(id_solicitud)
        self._cerrar()
        ultimo = self._ultimo()
        with self.assertRaises(ErrorRegla):
            self._abrir(id_solicitud)
        with self.assertRaises(ErrorRegla):
            self._cerrar()
        # Lo único nuevo es la alarma del intento denegado (RF-071), no la acción
        nuevas = self._nuevas(ultimo)
        self.assertEqual([f["accion"] for f in nuevas], ["alarma_acceso"])
        self.assertEqual(len(self._de("abrir_barrera", id_solicitud)), 1)

    def test_aprobacion_rechazada_no_deja_rastro(self):
        id_solicitud = self._permiso()
        ultimo = self._ultimo()
        # Ya está aprobada: una segunda decisión se rechaza
        with self._como("jefe_seg"):
            with self.assertRaises(ErrorRegla):
                repositorio.rechazar_solicitud(self._id("jefe_seg"), id_solicitud)
        self.assertEqual(self._nuevas(ultimo), [])

    def test_las_lecturas_no_se_apuntan(self):
        ultimo = self._ultimo("jefe_cien")
        variables = repositorio.variables_simulador()
        for variable in variables:
            minimo = variable["minimo_normal"] or 0
            repositorio.insertar_lectura(variable["id_variable"], float(minimo))
        self.assertEqual(self._nuevas(ultimo, "jefe_cien"), [])

    def test_orden_y_fechas(self):
        self._cerrar_si_abierta()
        self._abrir(self._permiso())
        self._cerrar()
        filas = self._registro()
        ids = [f["id_registro"] for f in filas]
        fechas = [f["fecha"] for f in filas]
        self.assertEqual(ids, sorted(ids, reverse=True))
        self.assertEqual(fechas, sorted(fechas, reverse=True))

    def test_cada_fila_dice_quien(self):
        id_solicitud = self._permiso()
        self._abrir(id_solicitud)
        self._cerrar()
        for accion, login in (("crear_solicitud", "seguridad1"),
                              ("aprobar_solicitud", "subjefe_seg"),
                              ("abrir_barrera", "jefesector_seg")):
            with self.subTest(accion=accion):
                fila = self._de(accion, id_solicitud)[0]
                self.assertEqual((fila["login"], fila["perfil"]), (login, "seguridad"))
        self.assertEqual(self._de("cerrar_barrera")[0]["login"], "jefesector_seg")

    def _cerrar_si_abierta(self) -> None:
        try:
            self._cerrar()
        except ErrorRegla:
            pass


if __name__ == "__main__":
    unittest.main()
