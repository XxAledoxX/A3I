"""RF-048 a RF-052: marcar un equipo «a revisar» con su solicitud, sensores sin
conexión y el estado del equipo en las pantallas.

Las de BD van en una transacción que se deshace. Las de pantalla no usan BD.

    python -m unittest -v tests.test_rf048_estado_equipos
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import simulador
from app import config
from app.controller import controlador_revision
from app.controller.controlador_revision import (
    MENSAJE_MOTIVO,
    MENSAJE_NINGUNO,
    ControladorRevision,
)
from app.model import repositorio
from app.model.repositorio import ErrorRegla
from app.view.panel_equipos import PanelEquipos
from app.view.panel_planta import TarjetaVariable
from app.view.revision import TEXTO_BOTON
from app.view.ventana_principal import VentanaPrincipal
from tests.bd import LOGINS_PRUEBA, PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

NO_PUEDES = "No puedes marcar ese equipo"


@unittest.skipUnless(hay_bd() and config.DB_PASSWORD_SIMULADOR, "Sin BD o sin a3i_simulador")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}
        self.ids = {v["nombre"]: v["id_variable"] for v in repositorio.variables_simulador()}

    def _como(self, login: str, funcion, *argumentos):
        cuenta = self.cuentas[login]
        with mock.patch.object(repositorio, "_perfil_conectado", cuenta["perfil"]):
            return funcion(cuenta["id_usuario"], *argumentos)

    def _estado(self, equipo: str, login: str = "jefe_tech") -> str:
        equipos = self._como(login, repositorio.estado_equipos)
        return next(e["estado"] for e in equipos if e["nombre"] == equipo)

    def _marcar(self, login: str, equipo: str, motivo: str = "Hace un ruido raro") -> int:
        return self._como(login, repositorio.marcar_a_revisar, equipo, motivo)

    def _rechaza(self, mensaje: str, login: str, *argumentos) -> None:
        with self.assertRaises(ErrorRegla) as error:
            self._marcar(login, *argumentos)
        self.assertEqual(str(error.exception), mensaje)

    # RF-050

    def test_sin_lecturas_sale_sin_conexion(self):
        repositorio.insertar_lectura(self.ids["caudal"], 11)
        self.assertEqual(self._estado("caudalimetro"), "operativo")
        # Una hora después sin más lecturas
        self._reloj(3600, "tech")
        self.assertEqual(self._estado("caudalimetro"), "sin_conexion")
        # Los actuadores no mandan lecturas: no se comprueban
        self.assertEqual(self._estado("turbina"), "operativo")

    def test_a_los_tres_intervalos(self):
        # La lectura sale en t0: si no, puede caer en t0 + 1 y a los 16 s seguir operativo
        repositorio._ejecutar("SET timestamp = %s", (self.t0,),
                              repositorio._credenciales_simulador())
        repositorio.insertar_lectura(self.ids["caudal"], 11)
        self._reloj(14, "tech")
        self.assertEqual(self._estado("caudalimetro"), "operativo")
        self._reloj(16, "tech")
        self.assertEqual(self._estado("caudalimetro"), "sin_conexion")

    def test_estado_del_equipo_en_las_lecturas(self):
        repositorio.insertar_lectura(self.ids["caudal"], 11)
        lecturas = {l["variable"]: l for l in self._como("cientifico1", repositorio.ultimas_lecturas)}
        self.assertEqual(lecturas["caudal"]["estado_equipo"], "operativo")
        self._reloj(3600)
        lecturas = {l["variable"]: l for l in self._como("cientifico1", repositorio.ultimas_lecturas)}
        self.assertEqual(lecturas["caudal"]["estado_equipo"], "sin_conexion")

    # RF-048 y RF-049

    def test_marcar_crea_la_solicitud(self):
        id_solicitud = self._marcar("cientifico1", "caudalimetro", "  Lecturas raras ")
        self.assertEqual(self._estado("caudalimetro"), "a_revisar")
        solicitud = next(s for s in self._como("cientifico1", repositorio.mis_solicitudes)
                         if s["id_solicitud"] == id_solicitud)
        self.assertEqual((solicitud["tipo"], solicitud["motivo"], solicitud["estado"]),
                         ("revision", "Lecturas raras", "pendiente"))
        # Ya no está entre los que se pueden marcar como operativos
        equipos = {e["nombre"]: e["estado"]
                   for e in self._como("cientifico1", repositorio.equipos_revisables)}
        self.assertEqual(equipos["caudalimetro"], "a_revisar")

    def test_quien_puede_marcar(self):
        esperados = {
            "cientifico1": {"caudalimetro", "sensor_aire", "sensor_ambiente", "bomba_agua",
                            "humidificador", "detector_llama"},
            "seguridad1": {"barrera", "camara", "detector_llama"},
            "tech1": {"barrera", "camara"},
            "tech2": {"sensor_interior", "detector_llama", "turbina"},
        }
        for login, equipos in esperados.items():
            with self.subTest(login=login):
                nombres = {e["nombre"] for e in self._como(login, repositorio.equipos_revisables)}
                self.assertEqual(nombres, equipos)
        self._rechaza(NO_PUEDES, "cientifico1", "turbina")
        self._rechaza(NO_PUEDES, "seguridad1", "caudalimetro")
        self._rechaza(NO_PUEDES, "tech1", "caudalimetro")
        self._rechaza(NO_PUEDES, "cientifico1", "no_existe")
        self._marcar("seguridad1", "barrera")
        self.assertEqual(self._estado("barrera"), "a_revisar")

    def test_reglas(self):
        for motivo in ("", "   ", None):
            with self.subTest(motivo=motivo):
                self._rechaza("El motivo es obligatorio", "cientifico1", "caudalimetro", motivo)
        self._marcar("cientifico1", "caudalimetro")
        self._rechaza("El equipo ya está a revisar", "jefe_cien", "caudalimetro")
        self._como("tech2", repositorio.cambiar_estado_llama, "detector_llama",
                   "mantenimiento", "Cambio de sensor")
        self._rechaza("El equipo está en mantenimiento", "cientifico1", "detector_llama")

    def test_con_el_usuario_de_bd_de_otro_perfil(self):
        cuenta = self.cuentas["seguridad1"]
        with mock.patch.object(repositorio, "_perfil_conectado", "cientificos"), \
                self.assertRaises(ErrorRegla) as error:
            repositorio.marcar_a_revisar(cuenta["id_usuario"], "barrera", "x")
        self.assertEqual(str(error.exception), "No autorizado")


class PruebasPantalla(unittest.TestCase):

    def test_estado_del_equipo_en_la_tarjeta(self):
        tarjeta = TarjetaVariable("caudal")
        lectura = {"variable": "caudal", "unidad": "L/min", "valor": 11, "fecha_hora": None,
                   "minimo_normal": 8, "maximo_normal": 15, "estado": "normal"}
        tarjeta.actualizar(dict(lectura, estado_equipo="operativo"))
        self.assertTrue(tarjeta.equipo.isHidden())
        for estado, texto in (("sin_conexion", "Sin conexión"), ("a_revisar", "Equipo a revisar"),
                              ("mantenimiento", "En mantenimiento")):
            with self.subTest(estado=estado):
                tarjeta.actualizar(dict(lectura, estado_equipo=estado))
                self.assertFalse(tarjeta.equipo.isHidden())
                self.assertEqual(tarjeta.equipo.text(), texto)

    def test_boton_en_el_panel_de_cada_perfil(self):
        for perfil in ("cientificos", "seguridad", "tech"):
            with self.subTest(perfil=perfil):
                ventana = VentanaPrincipal(perfil, "empleado")
                self.assertEqual(ventana.boton_revision.text(), TEXTO_BOTON)
                self.assertIs(ventana.boton_revision.parentWidget(), ventana.panel)

    def test_llama_sin_conexion_cuenta_como_operativa(self):
        panel = PanelEquipos("Dispositivos")
        panel.mostrar_equipos([{"nombre": "detector_llama", "sector": "critico",
                                "estado": "sin_conexion"}])
        self.assertFalse(panel.botones_llama["operativo"].isEnabled())
        self.assertTrue(panel.botones_llama["mantenimiento"].isEnabled())

    def test_simulador_sin_variables(self):
        variables = [{"nombre": "caudal"}, {"nombre": "llama"}, {"nombre": "calidad_aire"}]
        self.assertEqual(simulador.sin_variables(variables, ["caudal", "calidad_aire"]),
                         [{"nombre": "llama"}])


class PruebasControlador(unittest.TestCase):

    def setUp(self):
        self.repositorio = mock.patch.object(controlador_revision, "repositorio").start()
        self.vista = mock.patch.object(controlador_revision, "revision").start()
        self.vista.MARCABLES = ("operativo", "sin_conexion")
        self.addCleanup(mock.patch.stopall)
        self.repositorio.equipos_revisables.return_value = [
            {"nombre": "caudalimetro", "sector": "cientifico", "estado": "sin_conexion"},
            {"nombre": "bomba_agua", "sector": "cientifico", "estado": "a_revisar"},
        ]
        self.repositorio.marcar_a_revisar.return_value = 7
        self.refrescar = mock.Mock()
        self.boton = mock.Mock()
        self.controlador = ControladorRevision(mock.Mock(), self.boton, 4, self.refrescar)

    def test_solo_ofrece_los_que_funcionan_y_marca(self):
        self.vista.pedir_revision.return_value = ("caudalimetro", " Lecturas raras ")
        self.controlador.marcar()
        equipos = self.vista.pedir_revision.call_args.args[1]
        self.assertEqual([e["nombre"] for e in equipos], ["caudalimetro"])
        self.repositorio.marcar_a_revisar.assert_called_once_with(4, "caudalimetro",
                                                                  "Lecturas raras")
        self.assertIn("n.º 7", self.vista.avisar.call_args.args[1])
        self.refrescar.assert_called_once_with()

    def test_cancelar_motivo_vacio_y_error(self):
        self.vista.pedir_revision.return_value = None
        self.controlador.marcar()
        self.vista.pedir_revision.return_value = ("caudalimetro", "  ")
        self.controlador.marcar()
        self.assertEqual(self.vista.avisar.call_args.args[1], MENSAJE_MOTIVO)
        self.repositorio.marcar_a_revisar.assert_not_called()
        self.vista.pedir_revision.return_value = ("caudalimetro", "x")
        self.repositorio.marcar_a_revisar.side_effect = ErrorRegla("El equipo ya está a revisar")
        self.controlador.marcar()
        self.assertEqual(self.vista.avisar.call_args.args[1:], ("El equipo ya está a revisar",))
        self.refrescar.assert_not_called()

    def test_sin_equipos(self):
        self.repositorio.equipos_revisables.return_value = []
        self.controlador.marcar()
        self.assertEqual(self.vista.avisar.call_args.args[1], MENSAJE_NINGUNO)
        self.vista.pedir_revision.assert_not_called()


if __name__ == "__main__":
    unittest.main()
