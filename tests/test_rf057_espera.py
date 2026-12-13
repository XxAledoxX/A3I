"""RF-057: una orden a la vez y espera entre órdenes al mismo actuador.

Las de BD usan la BD de prueba recién reseteada (./db/reset_db.sh), se saltan
si MariaDB no está disponible y van en una transacción que se deshace al
acabar. La hora se mueve con _reloj (SET timestamp en la sesión), sin esperar.
Las de la vista no usan BD y van con Qt sin pantalla.

    python -m unittest -v tests.test_rf057_espera
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from app.model import repositorio
from app.model.repositorio import ErrorRegla
from app.view.vista_actuadores import (
    MENSAJE_ESPERA,
    MENSAJE_MOVIMIENTO,
    MENSAJE_PROHIBIDA,
    MENSAJE_RESTRINGIDA,
    VistaActuadores,
    aviso,
)
from tests.bd import PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

# Valor de espera_consigna_s en db/017_actuadores.sql
ESPERA_S = 20


def actuador(movimiento: str = "inmovil", espera: int = 0) -> dict:
    return {"nombre": "bomba_agua", "sector": "cientifico", "posicion": 50, "consigna": 50,
            "movimiento": movimiento, "estado": "operativo", "velocidad": 5,
            "max_normal": 80, "max_restringida": 95, "espera_restante_s": espera}


def _borrar(widget) -> None:
    widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


class PruebasAviso(unittest.TestCase):
    def test_prioridades(self):
        casos = [
            # (banda, hay_cambio, en_movimiento, espera_s) → aviso
            (("prohibida", True, True, 12), ("alarma", "Prohibida")),
            (("restringida", True, True, 12), ("aviso", "Restringida")),
            (("prohibida", False, False, 0), ("alarma", "Prohibida")),
            (("restringida", False, False, 0), ("aviso", "Restringida")),
            (("normal", True, True, 12), ("neutro", "Espera a que pare")),
            (("normal", True, True, 0), ("neutro", "Espera a que pare")),
            (("normal", False, True, 0), None),
            (("normal", False, True, 12), ("neutro", "Espera 12 s")),
            (("normal", True, False, 12), ("neutro", "Espera 12 s")),
            (("normal", False, False, 12), ("neutro", "Espera 12 s")),
            (("normal", True, False, 0), ("aviso", "Sin enviar")),
            (("normal", False, False, 0), None),
        ]
        for argumentos, esperado in casos:
            with self.subTest(argumentos=argumentos):
                self.assertEqual(aviso(*argumentos), esperado)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        cuenta = repositorio.buscar_por_login("cientifico1")
        self.id_usuario = cuenta["id_usuario"]
        self.parche = mock.patch.object(repositorio, "_perfil_conectado", cuenta["perfil"])
        self.parche.start()
        self.addCleanup(self.parche.stop)

    def _bomba(self) -> dict:
        filas = repositorio.estado_actuadores(self.id_usuario)
        return next(f for f in filas if f["nombre"] == "bomba_agua")

    def _fijar(self, consigna: int) -> None:
        repositorio.fijar_consigna(self.id_usuario, "bomba_agua", consigna)

    def _error(self, consigna: int) -> str:
        with self.assertRaises(ErrorRegla) as error:
            self._fijar(consigna)
        return str(error.exception)

    def _orden_quieta(self) -> None:
        """Una orden a la posición actual: el actuador no se mueve y solo queda la espera."""
        self._fijar(self._bomba()["posicion"])

    def test_en_movimiento_no_admite_otra_orden(self):
        self._reloj(0)
        posicion = self._bomba()["posicion"]
        self._fijar(posicion + 10)
        # Aunque haya pasado la espera, sigue moviéndose: no hay simulador
        self._reloj(ESPERA_S + 10)
        self.assertEqual(self._error(posicion + 20), MENSAJE_MOVIMIENTO)

    def test_la_banda_va_antes_que_el_movimiento(self):
        self._reloj(0)
        self._fijar(self._bomba()["posicion"] + 10)
        self.assertEqual(self._error(96), MENSAJE_PROHIBIDA)
        self.assertEqual(self._error(81), MENSAJE_RESTRINGIDA)

    def test_otra_orden_enseguida_espera(self):
        self._reloj(0)
        self._orden_quieta()
        self._reloj(5)
        self.assertEqual(self._error(30), MENSAJE_ESPERA.format(15))

    def test_justo_antes_rechazada_y_a_los_20_aceptada(self):
        self._reloj(0)
        self._orden_quieta()
        self._reloj(ESPERA_S - 1)
        self.assertEqual(self._error(30), MENSAJE_ESPERA.format(1))
        self._reloj(ESPERA_S)
        self._fijar(30)
        self.assertEqual(self._bomba()["consigna"], 30)

    def test_espera_exacta(self):
        self._reloj(0)
        self._orden_quieta()
        self._reloj(8)
        fila = self._bomba()
        self.assertIsNotNone(fila["fecha_consigna"])
        self.assertEqual(fila["espera_restante_s"], 12)

    def test_espera_con_la_hora_real(self):
        self._orden_quieta()
        fila = self._bomba()
        self.assertIsNotNone(fila["fecha_consigna"])
        self.assertTrue(1 <= fila["espera_restante_s"] <= ESPERA_S, fila["espera_restante_s"])

    def test_sin_ninguna_orden_no_hay_espera(self):
        for fila in repositorio.estado_actuadores(self.id_usuario):
            with self.subTest(nombre=fila["nombre"]):
                self.assertIsNone(fila["fecha_consigna"])
                self.assertEqual(fila["espera_restante_s"], 0)


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, self.vista)
        self.addCleanup(self.vista.temporizador.stop)
        self.pedidas = []
        self.vista.consigna_pedida.connect(lambda nombre, valor: self.pedidas.append((nombre, valor)))

    def _mostrar(self, **datos) -> None:
        self.vista.mostrar_actuadores([actuador(**datos)])
        self.tarjeta = self.vista.tarjetas["bomba_agua"]

    def _girar(self, valor: int) -> None:
        self.tarjeta.indicador.rueda.setValue(valor)

    def _enviar(self) -> mock.Mock:
        with mock.patch.object(self.vista, "confirmar", return_value=True) as confirmar:
            self.tarjeta.enviar.click()
        return confirmar

    def _mensaje_al_enviar(self) -> str | None:
        confirmar = self._enviar()
        confirmar.assert_not_called()
        self.assertEqual(self.pedidas, [])
        return None if self.vista.mensaje.isHidden() else self.vista.mensaje.text()

    def test_enviar_en_movimiento(self):
        self._mostrar(movimiento="en_movimiento")
        self._girar(60)
        self.assertEqual(self._mensaje_al_enviar(), MENSAJE_MOVIMIENTO)

    def test_enviar_con_espera(self):
        self._mostrar(espera=12)
        self._girar(60)
        self.assertEqual(self._mensaje_al_enviar(), MENSAJE_ESPERA.format(12))

    def test_enviar_la_banda_manda(self):
        self._mostrar(movimiento="en_movimiento", espera=12)
        self._girar(96)
        self.assertEqual(self._mensaje_al_enviar(), MENSAJE_PROHIBIDA)

    def test_enviar_sin_espera_como_antes(self):
        self._mostrar()
        self._girar(60)
        self._enviar().assert_called_once()
        self.assertEqual(self.pedidas, [("bomba_agua", 60)])

    def test_cuenta_atras(self):
        self._mostrar(espera=3)
        self._girar(60)
        self.assertTrue(self.vista.temporizador.isActive())
        self.vista._contar()
        self.assertEqual(self.tarjeta.aviso.text(), "Espera 2 s")
        # El refresco corrige con lo que dice la BD
        self._mostrar(espera=10)
        self.assertEqual(self.tarjeta.aviso.text(), "Espera 10 s")

    def test_al_llegar_a_cero_sin_enviar(self):
        self._mostrar(espera=2)
        self._girar(60)
        self.vista._contar()
        self.vista._contar()
        self.assertEqual(self.tarjeta.espera_s, 0)
        self.assertEqual(self.tarjeta.aviso.text(), "Sin enviar")
        # No baja de 0
        self.vista._contar()
        self.assertEqual(self.tarjeta.espera_s, 0)

    def test_el_temporizador_se_para_sin_esperas(self):
        self._mostrar(espera=1)
        self.assertTrue(self.vista.temporizador.isActive())
        self.vista._contar()
        self.assertFalse(self.vista.temporizador.isActive())
        self._mostrar()
        self.assertFalse(self.vista.temporizador.isActive())


if __name__ == "__main__":
    unittest.main()
