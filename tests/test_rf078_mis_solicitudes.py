"""RF-078: fase y caducadas en «Mis solicitudes».

Las de BD usan la BD de prueba (./db/reset_db.sh), se saltan si MariaDB no
está disponible y van en una transacción que se deshace al acabar. Todo se
hace con usuarios de Seguridad, para que vaya por la misma conexión. Las de
la vista no usan BD.

    python -m unittest -v tests.test_rf078_mis_solicitudes
"""

import os
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QLabel

from app.controller.controlador_permisos import ControladorPermisos
from app.controller.controlador_solicitudes import ControladorSolicitudes
from app.model import repositorio
from app.view.vista_permisos import VistaPermisos
from app.view.vista_solicitudes import ETIQUETA_AGOTADO, VistaSolicitudes, estado_mostrado
from tests.bd import PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

# Lo deja db/015_permisos.sql: aprobado hace dos horas y sin empezar
MOTIVO_CADUCADO = "Permiso de prueba sin empezar"
# Lo deja db/015_permisos.sql: en ejecución desde hace más de su duración
MOTIVO_AGOTADO = "Permiso de prueba con el tiempo agotado"


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("seguridad1", "subjefe_seg")}

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado",
                                 self.cuentas[login]["perfil"])

    def _mias(self) -> list[dict]:
        with self._como("seguridad1"):
            return repositorio.mis_solicitudes(self._id("seguridad1"))

    def _fila(self, id_solicitud: int) -> dict:
        return next(f for f in self._mias() if f["id_solicitud"] == id_solicitud)

    def _pedir(self) -> int:
        with self._como("seguridad1"):
            critico = next(s["id_sector"] for s in repositorio.sectores(self._id("seguridad1"))
                           if s["nombre"] == "critico")
            return repositorio.crear_solicitud(self._id("seguridad1"), "acceso_sector",
                                               "normal", "Prueba", critico, 30, None)

    def test_caducado_sin_llamar_a_caducar_permisos(self):
        # mis_solicitudes es lo primero que se llama: nadie ha pasado por caducar_permisos
        fila = next(f for f in self._mias() if f["motivo"] == MOTIVO_CADUCADO)
        self.assertEqual((fila["estado"], fila["fase"]), ("caducada", None))

    def test_aceptada_devuelve_su_fase(self):
        id_solicitud = self._pedir()
        self.assertEqual((self._fila(id_solicitud)["estado"], self._fila(id_solicitud)["fase"]),
                         ("pendiente", None))
        with self._como("subjefe_seg"):
            repositorio.aprobar_solicitud(self._id("subjefe_seg"), id_solicitud)
        fases = [self._fila(id_solicitud)["fase"]]
        with self._como("seguridad1"):
            repositorio.iniciar_permiso(self._id("seguridad1"), id_solicitud)
            fases.append(self._fila(id_solicitud)["fase"])
            repositorio.cerrar_permiso(self._id("seguridad1"), id_solicitud, "Hecho")
            fases.append(self._fila(id_solicitud)["fase"])
        self.assertEqual(fases, ["autorizada", "ejecucion", "cierre"])
        self.assertEqual(self._fila(id_solicitud)["estado"], "aceptada")

    def test_tiempo_agotado(self):
        filas = self._mias()
        agotados = [f["tiempo_agotado"] for f in filas if f["motivo"] == MOTIVO_AGOTADO]
        resto = [f["tiempo_agotado"] for f in filas if f["motivo"] != MOTIVO_AGOTADO]
        self.assertEqual(agotados, [1])
        self.assertTrue(resto)
        self.assertEqual(set(resto), {0})

    def _borrar(self, vista) -> None:
        vista.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_mis_solicitudes_ensena_tiempo_agotado(self):
        vista = VistaSolicitudes("Mis solicitudes", "seguridad")
        self.addCleanup(self._borrar, vista)
        self.controlador = ControladorSolicitudes(vista, self._id("seguridad1"))
        with self._como("seguridad1"):
            vista.abierta.emit()
        # La tabla sigue el orden de mis_solicitudes
        i = [f["motivo"] for f in self._mias()].index(MOTIVO_AGOTADO)
        estado = vista.tabla.cellWidget(i, 4).findChild(QLabel)
        self.assertEqual((estado.text(), estado.property("estado")),
                         (ETIQUETA_AGOTADO, "aviso"))

    def test_mis_permisos_activos_ensena_tiempo_agotado(self):
        vista = VistaPermisos("Mis permisos activos")
        self.addCleanup(self._borrar, vista)
        self.controlador = ControladorPermisos(vista, self._id("seguridad1"))
        with self._como("seguridad1"):
            vista.abierta.emit()
            filas = repositorio.mis_permisos_activos(self._id("seguridad1"))
        i = [f["tiempo_agotado"] for f in filas].index(1)
        fase = vista.tabla.cellWidget(i, 3).findChild(QLabel)
        self.assertEqual((fase.text(), fase.property("estado")), (ETIQUETA_AGOTADO, "aviso"))


class PruebasEstadoMostrado(unittest.TestCase):
    def test_casos(self):
        casos = [
            (("aceptada", "autorizada"), ("ok", "Autorizada")),
            (("aceptada", "ejecucion"), ("ok", "En ejecución")),
            (("aceptada", "cierre"), ("neutro", "Cerrada")),
            (("pendiente", None), ("neutro", "Pendiente")),
            (("rechazada", None), ("alarma", "Rechazada")),
            (("cancelada", None), ("neutro", "Cancelada")),
            (("caducada", None), ("neutro", "Caducada")),
            (("aceptada", "ejecucion", 1), ("aviso", "Tiempo agotado")),
            (("aceptada", "ejecucion", 0), ("ok", "En ejecución")),
        ]
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                self.assertEqual(estado_mostrado(*entrada), esperado)


def solicitud(id_solicitud: int, estado: str, fase: str | None, aprobaciones: int) -> dict:
    return {
        "id_solicitud": id_solicitud, "tipo": "acceso_sector", "prioridad": "normal",
        "estado": estado, "fase": fase, "sector": "critico", "dispositivo": None,
        "motivo": "Prueba", "duracion_min": 30,
        "fecha_creacion": datetime(2026, 11, 29, 10, 0), "fecha_resolucion": None,
        "fecha_caducidad": None, "aprobaciones": aprobaciones,
    }


class PruebasVista(unittest.TestCase):
    def test_columna_estado(self):
        vista = VistaSolicitudes("Mis solicitudes", "seguridad")
        vista.mostrar_solicitudes([
            solicitud(1, "aceptada", "autorizada", 1),
            solicitud(2, "aceptada", "ejecucion", 1),
            solicitud(3, "aceptada", "cierre", 1),
            solicitud(4, "caducada", None, 1),
        ])
        estados = [vista.tabla.cellWidget(i, 4).findChild(QLabel) for i in range(4)]
        self.assertEqual([e.text() for e in estados],
                         ["Autorizada", "En ejecución", "Cerrada", "Caducada"])
        self.assertEqual([e.property("estado") for e in estados],
                         ["ok", "ok", "neutro", "neutro"])
        self.assertEqual([vista.tabla.item(i, 5).text() for i in range(4)], ["1 de 1"] * 4)


if __name__ == "__main__":
    unittest.main()
