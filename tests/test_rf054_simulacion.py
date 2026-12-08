"""RF-054: el simulador mueve los actuadores.

El cálculo de las posiciones se prueba en tests/sql/pruebas_018.sql, con un
solo usuario de BD. Aquí, los permisos (se saltan si no hay a3i_simulador)
y el bucle del simulador con el repositorio simulado.

    python -m unittest -v tests.test_rf054_simulacion
"""

import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import pymysql

import simulador
from app import config
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from tests.bd import PruebaConTransaccion

VARIABLES = [
    {"id_variable": 6, "nombre": "caudal", "minimo_normal": 8, "maximo_normal": 15},
    {"id_variable": 7, "nombre": "llama", "minimo_normal": None, "maximo_normal": None},
]


def _hay_simulador() -> bool:
    if not config.DB_PASSWORD_SIMULADOR:
        return False
    try:
        repositorio.variables_simulador()
        return True
    except ErrorBaseDatos:
        return False


@unittest.skipUnless(_hay_simulador(), "Falta a3i_simulador (DB_SIMULADOR_PASSWORD) o MariaDB")
class PruebasPermisos(PruebaConTransaccion):
    def test_el_simulador_puede_llamarlo(self):
        # Solo a3i_simulador en la transacción; tras el reset no hay nada que mover
        repositorio.actualizar_actuadores()

    def test_el_simulador_no_toca_la_tabla(self):
        credenciales = (config.DB_USUARIO_SIMULADOR, config.DB_PASSWORD_SIMULADOR)
        with repositorio._conectar(*credenciales) as conexion, conexion.cursor() as cursor:
            for sql in ("SELECT * FROM a3i.actuador LIMIT 1",
                        "UPDATE a3i.actuador SET posicion = 0 WHERE 1 = 0"):
                with self.subTest(sql=sql), self.assertRaises(pymysql.err.OperationalError):
                    cursor.execute(sql)

    def test_los_perfiles_no_pueden_llamarlo(self):
        for perfil in ("cientificos", "seguridad", "tech"):
            with self.subTest(perfil=perfil), self.assertRaises(ErrorBaseDatos) as error:
                repositorio._ejecutar("CALL actualizar_actuadores()", (),
                                      config.USUARIOS_PERFIL[perfil])
            # Es la falta de permiso, no una regla del procedimiento
            self.assertNotIsInstance(error.exception, ErrorRegla)


class PruebasSimulador(unittest.TestCase):
    def setUp(self):
        self.llamadas = mock.Mock()
        self.llamadas.variables_simulador.return_value = VARIABLES
        for nombre in ("variables_simulador", "insertar_lectura", "actualizar_actuadores"):
            parche = mock.patch.object(repositorio, nombre,
                                       getattr(self.llamadas, nombre))
            parche.start()
            self.addCleanup(parche.stop)

    def _main(self, *opciones: str, vueltas: int = 1) -> tuple[int, str]:
        """Ejecuta el simulador; con más de una vuelta, Ctrl+C en el último sleep."""
        dormir = mock.Mock(side_effect=[None] * (vueltas - 1) + [KeyboardInterrupt])
        errores = io.StringIO()
        with mock.patch.object(sys, "argv", ["simulador.py", *opciones]), \
                mock.patch.object(simulador.time, "sleep", dormir), \
                redirect_stdout(io.StringIO()), redirect_stderr(errores):
            resultado = simulador.main()
        return resultado, errores.getvalue()

    def _orden(self) -> list[str]:
        return [llamada[0] for llamada in self.llamadas.mock_calls
                if llamada[0] != "variables_simulador"]

    def test_mueve_despues_de_las_lecturas_en_cada_vuelta(self):
        resultado, _ = self._main(vueltas=2)
        self.assertEqual(resultado, 0)
        vuelta = ["insertar_lectura", "insertar_lectura", "actualizar_actuadores"]
        self.assertEqual(self._orden(), vuelta * 2)

    def test_una_vez(self):
        resultado, _ = self._main("--una-vez")
        self.assertEqual(resultado, 0)
        self.assertEqual(self._orden(),
                         ["insertar_lectura", "insertar_lectura", "actualizar_actuadores"])

    def test_sin_actuadores(self):
        self._main("--sin-actuadores", vueltas=2)
        self.llamadas.actualizar_actuadores.assert_not_called()
        self.assertEqual(self.llamadas.insertar_lectura.call_count, 4)

    def test_error_al_mover_como_en_las_lecturas(self):
        self.llamadas.actualizar_actuadores.side_effect = ErrorBaseDatos("Sin conexión")
        resultado, error_mover = self._main("--una-vez")

        self.llamadas.actualizar_actuadores.side_effect = None
        self.llamadas.insertar_lectura.side_effect = ErrorBaseDatos("Sin conexión")
        resultado_lecturas, error_lecturas = self._main("--una-vez")

        self.assertEqual((resultado, resultado_lecturas), (1, 1))
        self.assertEqual(error_mover, error_lecturas)
        self.assertIn("que has hecho el reset", error_mover)


if __name__ == "__main__":
    unittest.main()
