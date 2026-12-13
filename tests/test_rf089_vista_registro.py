"""RF-089: pantalla «Registro» con sus filtros.

No usan BD: la vista recibe filas inventadas con las columnas de
consultar_registro y el controlador se prueba con el repositorio simulado.

    python -m unittest -v tests.test_rf089_vista_registro
"""

import os
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication

from app.controller import controlador_registro
from app.controller.controlador_permisos import MENSAJE_SIN_CONEXION
from app.controller.controlador_registro import ControladorRegistro
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.ventana_principal import VentanaPrincipal
from app.view.vista_registro import (
    ETIQUETAS_ACCION,
    MENSAJE_FECHAS,
    MENSAJE_LIMITE,
    MENSAJE_VACIO,
    VistaRegistro,
)

app = QApplication.instance() or QApplication([])


def fila(id_registro: int, accion: str = "abrir_barrera", login: str | None = "jefesector_seg",
         perfil: str | None = "seguridad", detalle: str | None = "Permiso de seguridad1") -> dict:
    return {"id_registro": id_registro, "fecha": datetime(2026, 12, 9, 16, 30, 5),
            "login": login, "perfil": perfil, "accion": accion, "objeto": "solicitud",
            "id_objeto": 3, "detalle": detalle}


class PruebasVista(unittest.TestCase):
    def setUp(self):
        self.vista = VistaRegistro("Registro")
        self.pedidas = []
        self.vista.consulta_pedida.connect(lambda *args: self.pedidas.append(args))

    def test_consulta_al_abrir_una_sola_vez(self):
        self.vista.show()
        self.vista.hide()
        self.vista.show()
        self.assertEqual(len(self.pedidas), 1)
        login, accion, desde, hasta = self.pedidas[0]
        self.assertEqual((login, accion), (None, None))
        self.assertEqual((hasta - desde).days, 7)
        self.assertEqual((hasta.hour, hasta.minute, hasta.second), (23, 59, 59))

    def test_filtros(self):
        self.vista.usuario.setText("  subjefe_seg ")
        self.vista.accion.setCurrentIndex(self.vista.accion.findData("aprobar_solicitud"))
        self.vista.boton_buscar.click()
        login, accion, _, _ = self.pedidas[-1]
        self.assertEqual((login, accion), ("subjefe_seg", "aprobar_solicitud"))

    def test_fechas_al_reves(self):
        self.vista.desde.setDate(QDate(2026, 12, 9))
        self.vista.hasta.setDate(QDate(2026, 12, 1))
        self.vista.boton_buscar.click()
        self.assertEqual(self.pedidas, [])
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_FECHAS)

    def test_todas_las_acciones_en_el_desplegable(self):
        claves = {self.vista.accion.itemData(i) for i in range(1, self.vista.accion.count())}
        self.assertEqual(claves, set(ETIQUETAS_ACCION))

    def test_tabla(self):
        self.vista.mostrar_registro([fila(2), fila(1, "cambiar_estado_dispositivo", None, None,
                                                 None)])
        tabla = self.vista.tabla
        self.assertEqual(tabla.rowCount(), 2)
        self.assertEqual([tabla.item(0, j).text() for j in range(5)],
                         ["09/12/2026 16:30:05", "jefesector_seg", "Seguridad",
                          "Abrir la barrera", "Permiso de seguridad1"])
        # Sin usuario (estado de un dispositivo): guiones
        self.assertEqual([tabla.item(1, j).text() for j in range(4)],
                         ["09/12/2026 16:30:05", "—", "—", "Estado de un dispositivo"])
        self.assertTrue(self.vista.mensaje.isHidden())

    def test_vacio_y_limite(self):
        self.vista.mostrar_registro([])
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_VACIO)
        self.vista.mostrar_registro([fila(i) for i in range(500)])
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_LIMITE)


class PruebasControlador(unittest.TestCase):
    def setUp(self):
        self.vista = VistaRegistro("Registro")
        self.repositorio = mock.patch.object(controlador_registro, "repositorio").start()
        self.addCleanup(mock.patch.stopall)
        self.controlador = ControladorRegistro(self.vista, 8)

    def test_pide_con_los_filtros(self):
        self.repositorio.consultar_registro.return_value = [fila(1)]
        desde, hasta = datetime(2026, 12, 1), datetime(2026, 12, 9, 23, 59, 59)
        self.controlador.consultar("jefe_seg", None, desde, hasta)
        self.repositorio.consultar_registro.assert_called_once_with(8, "jefe_seg", None,
                                                                   desde, hasta)
        self.assertEqual(self.vista.tabla.rowCount(), 1)

    def test_error_de_regla(self):
        self.repositorio.consultar_registro.side_effect = ErrorRegla("No autorizado")
        self.controlador.consultar(None, None, datetime.now(), datetime.now())
        self.assertEqual(self.vista.mensaje.text(), "No autorizado")

    def test_sin_conexion(self):
        self.repositorio.consultar_registro.side_effect = ErrorBaseDatos()
        self.controlador.consultar(None, None, datetime.now(), datetime.now())
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_SIN_CONEXION)


class PruebasVentana(unittest.TestCase):
    def test_todos_los_perfiles_tienen_registro(self):
        for perfil in ("cientificos", "seguridad", "tech"):
            with self.subTest(perfil=perfil):
                self.assertIsInstance(VentanaPrincipal(perfil, "empleado").registro,
                                      VistaRegistro)


if __name__ == "__main__":
    unittest.main()
