"""RF-060: pruebas que faltaban del bloque de actuadores y bandas (RF-046 a RF-059).

Las de BD usan la BD de prueba recién reseteada (./db/reset_db.sh), se saltan
si MariaDB no está disponible y van en una transacción que se deshace al
acabar. La hora se mueve con _reloj (SET timestamp en la sesión), sin esperar.
Las demás no usan BD y van con Qt sin pantalla.

    python -m unittest -v tests.test_rf060_actuadores
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from tests.bd import PruebaConTransaccion, hay_bd

# Valor de espera_consigna_s en db/017_actuadores.sql
ESPERA_S = 20

ACTUADORES = ("barrera", "camara", "bomba_agua", "humidificador", "turbina")

SI = "acepta"
NO = "No puedes manejar este actuador"
SIN_PERMISO = "sin permiso para llamarlo"

# fijar_consigna de cada usuario de prueba en cada actuador (apartado 5 de Reglas-acceso.pdf).
# Barrera y cámara no tienen bandas, pero «Este actuador no se maneja desde aquí» no se
# alcanza: solo Científicos llama a fijar_consigna y no puede manejar las del sector general
ACCESO = {
    "cientifico1": {"barrera": NO, "camara": NO, "bomba_agua": SI, "humidificador": SI,
                    "turbina": NO},
    "cientifico2": {"barrera": NO, "camara": NO, "bomba_agua": NO, "humidificador": NO,
                    "turbina": SI},
    "jefesector_cien": {"barrera": NO, "camara": NO, "bomba_agua": SI, "humidificador": SI,
                        "turbina": NO},
    "subjefe_cien": {"barrera": NO, "camara": NO, "bomba_agua": SI, "humidificador": SI,
                     "turbina": NO},
    "jefe_cien": {"barrera": NO, "camara": NO, "bomba_agua": SI, "humidificador": SI,
                  "turbina": SI},
    "seguridad1": dict.fromkeys(ACTUADORES, SIN_PERMISO),
    "tech1": dict.fromkeys(ACTUADORES, SIN_PERMISO),
}


class _ConUsuarios(PruebaConTransaccion):
    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login) for login in ACCESO}
        self.cuentas["jefe_seg"] = repositorio.buscar_por_login("jefe_seg")
        self.segundos = 0
        self._reloj(0)

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _fijar(self, login: str, nombre: str, consigna: int) -> None:
        with self._como(login):
            repositorio.fijar_consigna(self._id(login), nombre, consigna)

    def _resultado(self, login: str, nombre: str, consigna: int) -> str:
        """SI, el mensaje de la regla o SIN_PERMISO si no puede ni llamarlo."""
        try:
            self._fijar(login, nombre, consigna)
        except ErrorRegla as error:
            return str(error)
        except ErrorBaseDatos:
            return SIN_PERMISO
        return SI

    def _pasar(self, segundos: int) -> None:
        self.segundos += segundos
        self._reloj(self.segundos)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasTablaAcceso(_ConUsuarios):

    def test_fijar_consigna(self):
        for login, fila in ACCESO.items():
            for nombre, esperado in fila.items():
                with self.subTest(login=login, actuador=nombre):
                    # Pasa la espera de la orden anterior al mismo actuador
                    self._pasar(ESPERA_S + 1)
                    # 0 es donde están todos tras el reset: la orden no los mueve
                    self.assertEqual(self._resultado(login, nombre, 0), esperado)

    def test_actuadores_restringibles(self):
        for login, fila in ACCESO.items():
            with self.subTest(login=login), self._como(login):
                if SIN_PERMISO in fila.values():
                    with self.assertRaises(ErrorBaseDatos) as error:
                        repositorio.actuadores_restringibles(self._id(login))
                    self.assertNotIsInstance(error.exception, ErrorRegla)
                    continue
                nombres = {f["nombre"] for f in
                           repositorio.actuadores_restringibles(self._id(login))}
                self.assertEqual(nombres, {n for n, r in fila.items() if r == SI})


if __name__ == "__main__":
    unittest.main()
