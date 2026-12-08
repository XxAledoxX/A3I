"""RF-056: animación del indicador entre datos reales.

Sin BD. El tiempo se inyecta (Animacion recibe "ahora" y la vista usa
vista.reloj), así que no se espera de verdad. Van con Qt sin pantalla.

    python -m unittest -v tests.test_rf056_animacion
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from app import config
from app.controller.controlador_actuadores import ControladorActuadores
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.indicador_actuador import DURACION_DESLIZ, deslizar, posicion_prevista
from app.view.vista_actuadores import Animacion, VistaActuadores

app = QApplication.instance() or QApplication([])

PASO_S = 5
# Un poco menos que el deslizamiento entero
CASI = DURACION_DESLIZ - 0.01


def turbina(posicion: int = 40, consigna: int = 60, movimiento: str = "en_movimiento",
            velocidad: int = 2) -> dict:
    return {"nombre": "turbina", "sector": "critico", "posicion": posicion,
            "consigna": consigna, "movimiento": movimiento, "estado": "operativo",
            "velocidad": velocidad, "max_normal": 70, "max_restringida": 90,
            "espera_restante_s": 0}


def _borrar(widget) -> None:
    widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


class PruebasPrediccion(unittest.TestCase):
    def test_sube_a_su_velocidad(self):
        self.assertEqual(posicion_prevista(40, 60, 2, True, 2.5, PASO_S), 45)

    def test_baja_a_su_velocidad(self):
        self.assertEqual(posicion_prevista(60, 30, 5, True, 3, PASO_S), 45)

    def test_no_pasa_la_consigna(self):
        self.assertEqual(posicion_prevista(58, 60, 2, True, 4, PASO_S), 60)
        self.assertEqual(posicion_prevista(32, 30, 5, True, 4, PASO_S), 30)

    def test_no_pasa_un_paso_por_delante(self):
        self.assertEqual(posicion_prevista(0, 60, 5, True, 100, PASO_S), 25)

    def test_inmovil_es_el_real(self):
        self.assertEqual(posicion_prevista(40, 60, 2, False, 3, PASO_S), 40)
        self.assertEqual(posicion_prevista(40, 60, 0, True, 3, PASO_S), 40)


class PruebasAncla(unittest.TestCase):
    def setUp(self):
        self.animacion = Animacion(PASO_S)

    def _dato(self, ahora: float, posicion: int, consigna: int = 60,
              en_movimiento: bool = True) -> None:
        self.animacion.dato(posicion, consigna, 2, en_movimiento, ahora)

    def test_el_mismo_numero_no_reinicia(self):
        self._dato(0, 40)
        self._dato(3, 40)
        self.assertEqual(self.animacion.dibujada(3), 46)
        self.assertEqual(self.animacion.dibujada(4), 48)

    def test_un_numero_distinto_reinicia(self):
        self._dato(0, 40)
        self._dato(5, 50)
        self.assertEqual(self.animacion.dibujada(7), 54)

    def test_nunca_vuelve_atras_con_refrescos_repetidos(self):
        self._dato(0, 40)
        anterior = 40.0
        for ahora in (1, 2, 3, 4, 5, 6, 7):
            self._dato(ahora, 40)
            dibujada = self.animacion.dibujada(ahora)
            self.assertGreaterEqual(dibujada, anterior)
            anterior = dibujada
        self.assertEqual(anterior, 50)

    def test_quieto_mucho_tiempo_empieza_en_el_real(self):
        self._dato(0, 40, consigna=40, en_movimiento=False)
        # Diez minutos después llega la orden: el refresco trae 40 y en movimiento
        self._dato(600, 40, consigna=60)
        self.assertEqual(self.animacion.dibujada(600), 40)
        self.assertEqual(self.animacion.dibujada(601), 42)

    def test_de_quieto_a_en_movimiento_con_la_misma_consigna(self):
        self._dato(0, 40, en_movimiento=False)
        self._dato(600, 40)
        self.assertEqual(self.animacion.dibujada(600), 40)


class PruebasDeslizamiento(unittest.TestCase):
    def test_funcion(self):
        self.assertEqual(deslizar(40, 50, DURACION_DESLIZ / 2), 45)
        self.assertEqual(deslizar(40, 50, DURACION_DESLIZ), 50)
        self.assertLess(DURACION_DESLIZ, 1)

    def _llega(self, desde: int, hasta: int) -> None:
        animacion = Animacion(PASO_S)
        animacion.dato(desde, desde, 2, False, 0)
        animacion.dato(hasta, hasta, 2, False, 1)
        self.assertEqual(animacion.dibujada(1), desde)
        self.assertNotIn(animacion.dibujada(1 + CASI), (desde, hasta))
        self.assertEqual(animacion.dibujada(1 + DURACION_DESLIZ), hasta)

    def test_hacia_arriba(self):
        self._llega(40, 60)

    def test_hacia_abajo(self):
        self._llega(60, 40)

    def test_dato_por_detras_del_dibujo(self):
        animacion = Animacion(PASO_S)
        animacion.dato(40, 60, 2, True, 0)
        self.assertEqual(animacion.dibujada(5), 50)
        # Llega 46 cuando el dibujo iba por 50: vuelve hacia el real sin saltar
        animacion.dato(46, 60, 2, True, 5)
        self.assertEqual(animacion.dibujada(5), 50)
        self.assertAlmostEqual(animacion.dibujada(5 + DURACION_DESLIZ), 46 + 2 * DURACION_DESLIZ)


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, self.vista)
        self.addCleanup(self.vista.animador.stop)
        self.ahora = 1000.0
        self.vista.reloj = lambda: self.ahora

    def _pasar(self, segundos: float) -> None:
        self.ahora += segundos
        self.vista._animar()

    def _tarjeta(self):
        return self.vista.tarjetas["turbina"]

    def test_el_numero_es_el_real_aunque_el_dibujo_vaya_por_delante(self):
        self.vista.mostrar_actuadores([turbina()])
        self._pasar(2.5)
        self.assertEqual(self._tarjeta().indicador.posicion, 45)
        self.assertEqual(self._tarjeta().posicion.text(), "40 %")

    def test_sin_conexion_vuelve_al_real_y_se_queda(self):
        self.vista.mostrar_actuadores([turbina()])
        self._pasar(2.5)
        self.vista.sin_conexion()
        self._pasar(DURACION_DESLIZ)
        self.assertEqual(self._tarjeta().indicador.posicion, 40)
        self.assertFalse(self.vista.animador.isActive())
        self._pasar(10)
        self.assertEqual(self._tarjeta().indicador.posicion, 40)

    def test_el_temporizador_se_para_cuando_nada_se_mueve(self):
        self.vista.mostrar_actuadores([turbina(movimiento="inmovil", consigna=40)])
        self.assertFalse(self.vista.animador.isActive())
        self.vista.mostrar_actuadores([turbina()])
        self.assertTrue(self.vista.animador.isActive())
        # Al llegar al tope de un paso por delante ya no hay nada que mover
        self._pasar(PASO_S)
        self.assertFalse(self.vista.animador.isActive())

    def test_el_paso_del_simulador_llega_a_las_tarjetas(self):
        self.vista.mostrar_actuadores([turbina()])
        self.vista.poner_paso_simulador(2)
        self._pasar(10)
        self.assertEqual(self._tarjeta().indicador.posicion, 44)


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.vista = mock.Mock()
        self.refrescar = mock.Mock()
        self.controlador = ControladorActuadores(self.vista, 7, self.refrescar,
                                                 login="cientifico1",
                                                 cuenta_bloqueada=mock.Mock())

    def test_le_pasa_el_paso_del_simulador(self):
        self.vista.poner_paso_simulador.assert_called_once_with(config.SEGUNDOS_SIMULADOR)

    @mock.patch.object(repositorio, "fijar_consigna")
    def test_tras_enviar_pide_un_refresco(self, _):
        self.controlador.enviar("turbina", 60)
        self.refrescar.assert_called_once_with()

    def test_con_error_no_pide_refresco(self):
        for error in (ErrorRegla("El actuador todavía se está moviendo"),
                      ErrorBaseDatos("Error al modificar la base de datos")):
            with self.subTest(error=type(error).__name__), \
                    mock.patch.object(repositorio, "fijar_consigna", side_effect=error):
                self.controlador.enviar("turbina", 60)
                self.refrescar.assert_not_called()

    @mock.patch.object(repositorio, "fijar_consigna")
    def test_sin_refresco_no_falla(self, _):
        ControladorActuadores(mock.Mock(), 7, login="cientifico1",
                              cuenta_bloqueada=mock.Mock()).enviar("turbina", 60)


if __name__ == "__main__":
    unittest.main()
