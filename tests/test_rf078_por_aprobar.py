"""RF-078: pestaña «Por aprobar».

No usan BD: la vista recibe solicitudes inventadas con las columnas de
por_aprobar y el controlador se prueba con el repositorio simulado.

    python -m unittest -v tests.test_rf078_por_aprobar
"""

import os
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton

from app.controller import controlador_por_aprobar
from app.controller.controlador_por_aprobar import MENSAJE_SIN_CONEXION, ControladorPorAprobar
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.ventana_principal import VentanaPrincipal, secciones_menu, ve_por_aprobar
from app.view.vista_por_aprobar import MENSAJE_APROBADA, VistaPorAprobar

app = QApplication.instance() or QApplication([])

RANGOS = ["empleado", "jefe_sector", "subjefe_sector", "jefe_perfil", "subjefe_perfil"]


def solicitud(id_solicitud: int, solicitante: str = "Tech Dos", **extra) -> dict:
    datos = {
        "id_solicitud": id_solicitud, "tipo": "acceso_sector", "prioridad": "normal",
        "solicitante": solicitante, "sector": "general", "dispositivo": None,
        "motivo": "Prueba", "duracion_min": 30,
        "fecha_creacion": datetime(2026, 11, 29, 10, 0),
    }
    datos.update(extra)
    return datos


def _opciones(perfil: str, rango: str) -> list[str]:
    return [o for _, opciones in secciones_menu(perfil, rango) for o in opciones]


class PruebasMenu(unittest.TestCase):
    def test_quien_puede_aprobar(self):
        for rango in RANGOS:
            with self.subTest(rango=rango):
                self.assertEqual(ve_por_aprobar(rango), rango != "empleado")

    def test_por_aprobar_en_el_menu(self):
        for perfil in ("cientificos", "seguridad"):
            for rango in RANGOS:
                with self.subTest(perfil=perfil, rango=rango):
                    self.assertEqual("Por aprobar" in _opciones(perfil, rango),
                                     rango != "empleado")

    def test_tech_nunca_tiene_por_aprobar(self):
        for rango in RANGOS:
            with self.subTest(rango=rango):
                self.assertNotIn("Por aprobar", _opciones("tech", rango))

    def test_niveles_sigue_igual(self):
        for rango in RANGOS:
            with self.subTest(rango=rango):
                self.assertEqual("Niveles" in _opciones("seguridad", rango),
                                 rango in ("jefe_perfil", "subjefe_perfil"))

    def test_la_ventana_crea_la_vista_solo_si_se_ve(self):
        self.assertIsInstance(VentanaPrincipal("seguridad", "jefe_sector").por_aprobar,
                              VistaPorAprobar)
        self.assertIsNone(VentanaPrincipal("cientificos", "empleado").por_aprobar)
        self.assertIsNone(VentanaPrincipal("tech", "jefe_perfil").por_aprobar)


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaPorAprobar("Por aprobar")

    def _boton(self, fila: int, texto: str) -> QPushButton:
        caja = self.vista.tabla.cellWidget(fila, self.vista.tabla.columnCount() - 1)
        return next(b for b in caja.findChildren(QPushButton) if b.text() == texto)

    def test_tabla_con_las_solicitudes(self):
        self.vista.mostrar_solicitudes([
            solicitud(1, prioridad="alta"),
            solicitud(2, "Científico Uno", tipo="revision", sector="cientifico",
                      dispositivo="sensor_ambiente"),
        ])
        tabla = self.vista.tabla
        self.assertEqual(tabla.rowCount(), 2)
        self.assertTrue(self.vista.vacia.isHidden())
        fila = [tabla.item(0, j).text() for j in range(8)]
        self.assertEqual(fila[0], "29/11/2026 10:00")
        self.assertEqual(fila[1:4], ["Alta", "Acceso a un sector", "Tech Dos"])
        self.assertEqual(fila[5:7], ["—", "30 min"])
        self.assertNotEqual(tabla.item(1, 5).text(), "—")

    def test_lista_vacia(self):
        self.vista.mostrar_solicitudes([])
        self.assertEqual(self.vista.tabla.rowCount(), 0)
        self.assertFalse(self.vista.vacia.isHidden())

    def test_aprobar_emite_id_y_comentario(self):
        self.vista.mostrar_solicitudes([solicitud(7)])
        emitidas = []
        self.vista.aprobacion_pedida.connect(lambda *a: emitidas.append(a))
        with mock.patch.object(self.vista, "pedir_aprobacion",
                               return_value=("Visto", "secreta")) as pedir:
            self._boton(0, "Aprobar").click()
        self.assertEqual(emitidas, [(7, "Visto", "secreta")])
        self.assertEqual(pedir.call_args.args[1], "¿Aprobar la solicitud de Tech Dos?")

    def test_rechazar_sin_comentario(self):
        self.vista.mostrar_solicitudes([solicitud(7)])
        emitidas = []
        self.vista.rechazo_pedido.connect(lambda *a: emitidas.append(a))
        with mock.patch.object(self.vista, "pedir_comentario", return_value=""):
            self._boton(0, "Rechazar").click()
        self.assertEqual(emitidas, [(7, "")])

    def test_cancelar_el_dialogo_no_hace_nada(self):
        self.vista.mostrar_solicitudes([solicitud(7)])
        emitidas = []
        self.vista.aprobacion_pedida.connect(lambda *a: emitidas.append(a))
        self.vista.rechazo_pedido.connect(lambda *a: emitidas.append(a))
        with mock.patch.object(self.vista, "pedir_comentario", return_value=None), \
                mock.patch.object(self.vista, "pedir_aprobacion", return_value=None):
            self._boton(0, "Aprobar").click()
            self._boton(0, "Rechazar").click()
        self.assertEqual(emitidas, [])


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.vista = VistaPorAprobar("Por aprobar")
        self.repositorio = mock.patch.object(controlador_por_aprobar, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.repositorio.por_aprobar.return_value = [solicitud(1), solicitud(2)]
        # La contraseña se da por buena: la reautenticación la prueba test_rf059
        mock.patch.object(controlador_por_aprobar.reautenticacion, "comprobar",
                          return_value=True).start()
        self.controlador = ControladorPorAprobar(self.vista, 9, login="jefe_tech",
                                                 cuenta_bloqueada=mock.Mock())

    def test_carga_al_abrir(self):
        self.vista.abierta.emit()
        self.repositorio.por_aprobar.assert_called_with(9)
        self.assertEqual(self.vista.tabla.rowCount(), 2)

    def test_aprobar_y_recargar(self):
        self.repositorio.por_aprobar.return_value = [solicitud(2)]
        self.vista.aprobacion_pedida.emit(1, "Visto", "secreta")
        self.repositorio.aprobar_solicitud.assert_called_once_with(9, 1, "Visto")
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_APROBADA)
        self.assertEqual(self.vista.tabla.rowCount(), 1)

    def test_rechazar(self):
        self.vista.rechazo_pedido.emit(2, "")
        self.repositorio.rechazar_solicitud.assert_called_once_with(9, 2, "")
        self.repositorio.aprobar_solicitud.assert_not_called()

    def test_error_de_regla_muestra_el_mensaje_de_la_bd(self):
        self.repositorio.aprobar_solicitud.side_effect = ErrorRegla(
            "La solicitud ya no está pendiente")
        self.vista.aprobacion_pedida.emit(1, "", "secreta")
        self.assertEqual(self.vista.mensaje.text(), "La solicitud ya no está pendiente")
        self.repositorio.por_aprobar.assert_called_with(9)

    def test_sin_conexion(self):
        self.repositorio.por_aprobar.side_effect = ErrorBaseDatos()
        self.vista.abierta.emit()
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_SIN_CONEXION)


if __name__ == "__main__":
    unittest.main()
