"""RF-078: pestaña «Mis permisos activos».

No usan BD: la vista recibe permisos inventados con las columnas de
mis_permisos_activos y los controladores se prueban con el repositorio simulado.

    python -m unittest -v tests.test_rf078_permisos
"""

import os
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QTabWidget

from app.controller import controlador_permisos, controlador_solicitudes
from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION, ControladorPermisos
from app.controller.controlador_solicitudes import ControladorSolicitudes
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.ventana_principal import VentanaPrincipal, secciones_menu
from app.view.vista_permisos import (
    MENSAJE_CERRADO,
    MENSAJE_INICIADO,
    MENSAJE_JUSTIFICACION,
    VistaPermisos,
)
from app.view.vista_solicitudes import VistaSolicitudes

app = QApplication.instance() or QApplication([])

RANGOS = ["empleado", "jefe_sector", "subjefe_sector", "jefe_perfil", "subjefe_perfil"]


def permiso(id_solicitud: int, fase: str = "autorizada", **extra) -> dict:
    datos = {
        "id_solicitud": id_solicitud, "tipo": "acceso_sector", "sector": "general",
        "dispositivo": None, "fase": fase, "fecha_inicio": None,
        "fecha_limite": datetime(2026, 11, 29, 11, 0),
    }
    datos.update(extra)
    return datos


def _opciones(perfil: str, rango: str) -> list[str]:
    return [o for _, opciones in secciones_menu(perfil, rango) for o in opciones]


class PruebasMenu(unittest.TestCase):
    def test_permisos_en_el_menu_con_cualquier_rango(self):
        for perfil in ("cientificos", "seguridad"):
            for rango in RANGOS:
                with self.subTest(perfil=perfil, rango=rango):
                    self.assertIn("Mis permisos activos", _opciones(perfil, rango))

    def test_tech_los_tiene_en_solicitudes_y_permisos(self):
        for rango in RANGOS:
            with self.subTest(rango=rango):
                opciones = _opciones("tech", rango)
                self.assertIn("Solicitudes y permisos", opciones)
                self.assertNotIn("Mis permisos activos", opciones)

    def test_la_ventana_crea_la_vista_en_los_tres_perfiles(self):
        for perfil in ("cientificos", "seguridad", "tech"):
            with self.subTest(perfil=perfil):
                ventana = VentanaPrincipal(perfil, "empleado")
                self.assertIsInstance(ventana.permisos, VistaPermisos)
                self.assertIsInstance(ventana.solicitudes, VistaSolicitudes)


class PruebasPestanasTech(unittest.TestCase):
    def setUp(self):
        self.ventana = VentanaPrincipal("tech", "empleado")
        self.addCleanup(self._cerrar)
        self.ventana.show()
        self.abiertas = []
        self.ventana.solicitudes.abierta.connect(lambda: self.abiertas.append("solicitudes"))
        self.ventana.permisos.abierta.connect(lambda: self.abiertas.append("permisos"))
        boton = next(b for b in self.ventana.botones_menu.buttons()
                     if b.text() == "Solicitudes y permisos")
        boton.click()
        app.processEvents()
        self.pestanas = self.ventana.paginas.currentWidget()

    def _cerrar(self):
        # Una ventana mostrada que se queda viva hasta el final hace fallar a Qt al salir
        self.ventana.close()
        self.ventana.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_dos_pestanas(self):
        self.assertIsInstance(self.pestanas, QTabWidget)
        self.assertEqual([self.pestanas.tabText(i) for i in range(self.pestanas.count())],
                         ["Mis solicitudes", "Mis permisos activos"])

    def test_cada_pestana_se_recarga_al_mostrarse(self):
        self.assertEqual(self.abiertas, ["solicitudes"])
        self.pestanas.setCurrentIndex(1)
        app.processEvents()
        self.assertEqual(self.abiertas, ["solicitudes", "permisos"])
        self.pestanas.setCurrentIndex(0)
        app.processEvents()
        self.assertEqual(self.abiertas, ["solicitudes", "permisos", "solicitudes"])

    def test_el_controlador_de_solicitudes_de_tech_sigue_funcionando(self):
        repositorio = mock.patch.object(controlador_solicitudes, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        repositorio.sectores.return_value = []
        repositorio.mis_solicitudes.return_value = []
        self.controlador = ControladorSolicitudes(self.ventana.solicitudes, 4)
        self.pestanas.setCurrentIndex(1)
        self.pestanas.setCurrentIndex(0)
        app.processEvents()
        repositorio.mis_solicitudes.assert_called_with(4)


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaPermisos("Mis permisos activos")

    def _botones(self, fila: int) -> list[str]:
        caja = self.vista.tabla.cellWidget(fila, 6)
        return [b.text() for b in caja.findChildren(QPushButton)] if caja else []

    def _pulsar(self, fila: int, texto: str) -> None:
        caja = self.vista.tabla.cellWidget(fila, 6)
        next(b for b in caja.findChildren(QPushButton) if b.text() == texto).click()

    def test_tabla_con_los_permisos(self):
        self.vista.mostrar_permisos([
            permiso(1),
            permiso(2, "ejecucion", dispositivo="sensor_ambiente", sector="cientifico",
                    tipo="revision", fecha_inicio=datetime(2026, 11, 29, 10, 15),
                    fecha_limite=datetime(2026, 11, 29, 10, 45)),
        ])
        tabla = self.vista.tabla
        self.assertEqual(tabla.rowCount(), 2)
        self.assertTrue(self.vista.vacia.isHidden())
        self.assertEqual([tabla.item(0, j).text() for j in (0, 2, 4, 5)],
                         ["Acceso a un sector", "—", "—", "29/11/2026 11:00"])
        self.assertEqual(tabla.cellWidget(0, 3).findChild(QLabel).text(), "Autorizada")
        self.assertEqual(tabla.cellWidget(1, 3).findChild(QLabel).text(), "En ejecución")
        self.assertEqual(tabla.item(1, 4).text(), "29/11/2026 10:15")
        self.assertNotEqual(tabla.item(1, 2).text(), "—")

    def test_tiempo_agotado_mantiene_cerrar(self):
        self.vista.mostrar_permisos([permiso(1, "ejecucion", tiempo_agotado=1),
                                     permiso(2, "ejecucion", tiempo_agotado=0)])
        fases = [self.vista.tabla.cellWidget(i, 3).findChild(QLabel) for i in range(2)]
        self.assertEqual([(f.text(), f.property("estado")) for f in fases],
                         [("Tiempo agotado", "aviso"), ("En ejecución", "ok")])
        self.assertEqual(self._botones(0), ["Cerrar"])

    def test_boton_segun_la_fase(self):
        self.vista.mostrar_permisos([permiso(1), permiso(2, "ejecucion")])
        self.assertEqual(self._botones(0), ["Iniciar"])
        self.assertEqual(self._botones(1), ["Cerrar"])

    def test_lista_vacia(self):
        self.vista.mostrar_permisos([])
        self.assertFalse(self.vista.vacia.isHidden())

    def test_iniciar(self):
        self.vista.mostrar_permisos([permiso(5)])
        emitidas = []
        self.vista.inicio_pedido.connect(emitidas.append)
        with mock.patch.object(self.vista, "confirmar", return_value=False):
            self._pulsar(0, "Iniciar")
        self.assertEqual(emitidas, [])
        with mock.patch.object(self.vista, "confirmar", return_value=True):
            self._pulsar(0, "Iniciar")
        self.assertEqual(emitidas, [5])

    def test_cerrar_con_justificacion(self):
        self.vista.mostrar_permisos([permiso(5, "ejecucion")])
        emitidas = []
        self.vista.cierre_pedido.connect(lambda *a: emitidas.append(a))
        with mock.patch.object(self.vista, "pedir_justificacion", return_value="Revisado"):
            self._pulsar(0, "Cerrar")
        self.assertEqual(emitidas, [(5, "Revisado")])

    def test_cerrar_sin_justificacion_avisa_sin_emitir(self):
        self.vista.mostrar_permisos([permiso(5, "ejecucion")])
        emitidas = []
        self.vista.cierre_pedido.connect(lambda *a: emitidas.append(a))
        for texto in ("", "   \n "):
            with self.subTest(texto=texto), \
                    mock.patch.object(self.vista, "pedir_justificacion", return_value=texto):
                self._pulsar(0, "Cerrar")
                self.assertEqual(self.vista.mensaje.text(), MENSAJE_JUSTIFICACION)
        self.assertEqual(emitidas, [])

    def test_cerrar_cancelado_no_hace_nada(self):
        self.vista.mostrar_permisos([permiso(5, "ejecucion")])
        emitidas = []
        self.vista.cierre_pedido.connect(lambda *a: emitidas.append(a))
        with mock.patch.object(self.vista, "pedir_justificacion", return_value=None):
            self._pulsar(0, "Cerrar")
        self.assertEqual(emitidas, [])
        self.assertEqual(self.vista.mensaje.text(), "")


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.vista = VistaPermisos("Mis permisos activos")
        self.repositorio = mock.patch.object(controlador_permisos, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.repositorio.mis_permisos_activos.return_value = [permiso(1)]
        self.controlador = ControladorPermisos(self.vista, 3)

    def test_carga_al_abrir(self):
        self.vista.abierta.emit()
        self.repositorio.mis_permisos_activos.assert_called_with(3)
        self.assertEqual(self.vista.tabla.rowCount(), 1)

    def test_iniciar_y_recargar(self):
        self.repositorio.mis_permisos_activos.return_value = [permiso(1, "ejecucion")]
        self.vista.inicio_pedido.emit(1)
        self.repositorio.iniciar_permiso.assert_called_once_with(3, 1)
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_INICIADO)
        self.assertEqual(self.vista.tabla.item(0, 0).text(), "Acceso a un sector")

    def test_cerrar_pasa_la_justificacion(self):
        self.vista.cierre_pedido.emit(1, "Revisado")
        self.repositorio.cerrar_permiso.assert_called_once_with(3, 1, "Revisado")
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_CERRADO)

    def test_error_de_regla_muestra_el_mensaje_y_recarga(self):
        self.repositorio.iniciar_permiso.side_effect = ErrorRegla("El permiso ha caducado")
        self.repositorio.mis_permisos_activos.return_value = []
        self.vista.inicio_pedido.emit(1)
        self.assertEqual(self.vista.mensaje.text(), "El permiso ha caducado")
        self.repositorio.mis_permisos_activos.assert_called_with(3)
        self.assertEqual(self.vista.tabla.rowCount(), 0)

    def test_sin_conexion(self):
        self.repositorio.mis_permisos_activos.side_effect = ErrorBaseDatos()
        self.vista.abierta.emit()
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_SIN_CONEXION)


if __name__ == "__main__":
    unittest.main()
