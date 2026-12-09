"""RF-087: ningún usuario de la app toca el registro de auditoría.

Usan la BD de prueba (./db/reset_db.sh) y se saltan si MariaDB no está
disponible. Lo que solo puede probar root (que UPDATE y DELETE fallan) está
en tests/sql/pruebas_024.sql.

    python -m unittest -v tests.test_rf087_auditoria
"""

import unittest

from app import config
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos
from tests.bd import PruebaConTransaccion, hay_bd

TABLA = "a3i_auditoria.registro"


def _usuarios_app() -> list[tuple[str, str]]:
    return [repositorio._credenciales_login(), *config.USUARIOS_PERFIL.values(),
            (config.DB_USUARIO_SIMULADOR, config.DB_PASSWORD_SIMULADOR)]


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasPermisosAuditoria(PruebaConTransaccion):

    def test_nadie_lee_el_registro(self):
        for credenciales in _usuarios_app():
            with self.subTest(usuario=credenciales[0]):
                with self.assertRaises(ErrorBaseDatos):
                    repositorio._consultar_todos(f"SELECT * FROM {TABLA}", (), credenciales)

    def test_nadie_escribe_registros_falsos(self):
        for credenciales in _usuarios_app():
            with self.subTest(usuario=credenciales[0]):
                with self.assertRaises(ErrorBaseDatos):
                    repositorio._ejecutar(
                        f"INSERT INTO {TABLA} (accion) VALUES ('falsa')", (), credenciales)

    def test_nadie_cambia_ni_borra(self):
        for credenciales in _usuarios_app():
            with self.subTest(usuario=credenciales[0]):
                with self.assertRaises(ErrorBaseDatos):
                    repositorio._ejecutar(
                        f"UPDATE {TABLA} SET detalle = 'cambiado'", (), credenciales)
                with self.assertRaises(ErrorBaseDatos):
                    repositorio._ejecutar(f"DELETE FROM {TABLA}", (), credenciales)

    def test_nadie_borra_la_bd(self):
        for credenciales in _usuarios_app():
            with self.subTest(usuario=credenciales[0]):
                with self.assertRaises(ErrorBaseDatos):
                    repositorio._ejecutar("DROP DATABASE a3i_auditoria", (), credenciales)


if __name__ == "__main__":
    unittest.main()
