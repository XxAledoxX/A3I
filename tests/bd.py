"""Pruebas que cambian la BD: cada una va en una transacción que se deshace al acabar."""

import time
import unittest
from unittest import mock

import pymysql

from app import config
from app.model import repositorio

# Cuentas de db/003_datos_prueba.sql
LOGINS_PRUEBA = (
    "cientifico1", "seguridad1", "tech1", "cientifico2", "jefesector_cien",
    "subjefe_cien", "jefe_cien", "jefesector_seg", "subjefe_seg", "jefe_seg",
    "tech2", "subjefe_tech", "jefe_tech",
)

# Empiezan así en db/003_datos_prueba.sql
CUENTA_BLOQUEADA = ("tech_bloqueado", "Tech_bloqueado.Prueba")
CUENTA_DESACTIVADA = ("tech_desactivado", "Tech_desactivado.Prueba")


def hay_bd() -> bool:
    try:
        repositorio._conectar(*repositorio._credenciales_login()).close()
        return True
    except (pymysql.Error, repositorio.ErrorBaseDatos):
        return False


def estado_cuentas() -> dict[str, tuple]:
    """Intentos fallidos y estado de cada cuenta de prueba."""
    cuentas = {}
    for login in LOGINS_PRUEBA:
        fila = repositorio.buscar_por_login(login)
        cuentas[login] = (fila["intentos_fallidos"], fila["estado"])
    return cuentas


class _SinCerrar:
    """Deja abierta la conexión al salir del with, para seguir en la transacción."""

    def __init__(self, conexion) -> None:
        self.conexion = conexion

    def __enter__(self):
        return self.conexion

    def __exit__(self, *_) -> bool:
        return False

    def close(self) -> None:
        pass


class PruebaConTransaccion(unittest.TestCase):
    """Una conexión por usuario de BD durante la prueba y ROLLBACK al final."""

    def setUp(self):
        self.conexiones = {}
        # Instante de partida de _reloj, en segundos enteros como las fechas de la BD
        self.t0 = int(time.time())
        conectar = repositorio._conectar

        def conectar_sin_guardar(usuario: str, contrasena: str) -> _SinCerrar:
            if usuario not in self.conexiones:
                conexion = conectar(usuario, contrasena)
                conexion.autocommit(False)
                # Así cada conexión ve lo que las demás aún no han confirmado:
                # el bloqueo lo hace a3i_login y el aviso lo lee el perfil
                with conexion.cursor() as cursor:
                    cursor.execute("SET SESSION TRANSACTION ISOLATION LEVEL READ UNCOMMITTED")
                self.conexiones[usuario] = conexion
            return _SinCerrar(self.conexiones[usuario])

        parche = mock.patch.object(repositorio, "_conectar", conectar_sin_guardar)
        parche.start()
        # Se ejecutan al revés: primero se quita el parche y luego se deshace todo
        self.addCleanup(self._deshacer)
        self.addCleanup(parche.stop)

    def _reloj(self, segundos: int, perfil: str = "cientificos") -> None:
        """Pone NOW() en t0 + segundos solo en la conexión de ese perfil."""
        repositorio._ejecutar("SET timestamp = %s", (self.t0 + segundos,),
                              config.USUARIOS_PERFIL[perfil])

    def _deshacer(self) -> None:
        for conexion in self.conexiones.values():
            conexion.rollback()
            conexion.close()
