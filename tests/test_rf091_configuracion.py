"""RF-091: Tech cambia umbrales y bandas con un permiso de cambio de un solo uso.

Las de BD van en una transacción que se deshace. Las de pantalla no usan BD.

    python -m unittest -v tests.test_rf091_configuracion
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app import config
from app.controller import controlador_configuracion
from app.controller.controlador_configuracion import (
    MENSAJE_BANDAS,
    MENSAJE_HECHO,
    MENSAJE_RANGO,
    MENSAJE_SIN_PERMISO,
    ControladorConfiguracion,
    comprobar,
)
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from app.view.configuracion import TEXTO_CONFIGURAR, DialogoConfiguracion
from app.view.ventana_principal import VentanaPrincipal
from tests.bd import LOGINS_PRUEBA, PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

SIN_PERMISO = "Necesitas un permiso de cambio en marcha para ese equipo"
DURACION_MIN = 30

VARIABLE = {"dispositivo": "caudalimetro", "sector": "cientifico", "variable": "caudal",
            "unidad": "L/min", "minimo_normal": 8, "maximo_normal": 15,
            "max_normal": None, "max_restringida": None, "velocidad": None}
ACTUADOR = {"dispositivo": "turbina", "sector": "critico", "variable": None, "unidad": None,
            "minimo_normal": None, "maximo_normal": None,
            "max_normal": 70, "max_restringida": 90, "velocidad": 2}


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        # Va antes del super: se ejecuta después de deshacer la transacción
        self.addCleanup(self._cerrar_permisos)
        self.permisos = []
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}
        jefe = self.cuentas["jefe_tech"]["id_usuario"]
        with mock.patch.object(repositorio, "_perfil_conectado", "tech"):
            self.sectores = {s["nombre"]: s["id_sector"] for s in repositorio.sectores(jefe)}
            self.equipos = {}
            for nombre, id_sector in self.sectores.items():
                for d in repositorio.dispositivos_sector(jefe, id_sector):
                    self.equipos[d["nombre"]] = (d["id_dispositivo"], id_sector)

    def _como(self, login: str, funcion, *argumentos):
        cuenta = self.cuentas[login]
        with mock.patch.object(repositorio, "_perfil_conectado", cuenta["perfil"]):
            return funcion(cuenta["id_usuario"], *argumentos)

    def _confirmar(self, login: str) -> None:
        usuario = config.USUARIOS_PERFIL[self.cuentas[login]["perfil"]][0]
        self.conexiones[usuario].commit()

    def _permiso(self, login: str, equipo: str, aprueba: str, tipo: str = "cambio_equipo",
                 iniciar: bool = True) -> int:
        """Pedida y aprobada (confirmado) y, si toca, empezada (se deshace al acabar)."""
        id_dispositivo, id_sector = self.equipos[equipo]
        # Lo pide Tech y lo aprueba otro perfil, con otra conexión: si no se confirma,
        # la aprobación espera al bloqueo de la fila nueva
        id_solicitud = self._como(login, repositorio.crear_solicitud, tipo, "normal",
                                  "Ajustar umbrales", id_sector, DURACION_MIN, id_dispositivo)
        self._confirmar(login)
        self.permisos.append((login, id_solicitud))
        self._como(aprueba, repositorio.aprobar_solicitud, id_solicitud)
        self._confirmar(aprueba)
        if iniciar:
            self._como(login, repositorio.iniciar_permiso, id_solicitud)
        return id_solicitud

    def _cerrar_permisos(self) -> None:
        """Los permisos confirmados se gastan y se cierran para no dejarlos activos."""
        for login, id_solicitud in self.permisos:
            for funcion, argumentos in ((repositorio.iniciar_permiso, ()),
                                        (repositorio.cerrar_permiso, ("Prueba",))):
                try:
                    self._como(login, funcion, id_solicitud, *argumentos)
                except ErrorRegla:
                    pass

    def _rango(self, variable: str) -> tuple[float, float]:
        fila = next(v for v in repositorio.variables_simulador() if v["nombre"] == variable)
        return float(fila["minimo_normal"]), float(fila["maximo_normal"])

    def _rechaza(self, mensaje: str, login: str, funcion, *argumentos) -> None:
        with self.assertRaises(ErrorRegla) as error:
            self._como(login, funcion, *argumentos)
        self.assertEqual(str(error.exception), mensaje)

    def test_sin_permiso_no_hay_nada(self):
        self.assertEqual(self._como("subjefe_tech", repositorio.equipos_configurables), [])
        self._rechaza(SIN_PERMISO, "subjefe_tech", repositorio.configurar_variable,
                      "caudal", 9, 16)
        self.assertEqual(self._rango("caudal"), (8, 15))

    def test_cambia_umbrales_una_sola_vez(self):
        self._permiso("subjefe_tech", "caudalimetro", "jefesector_cien")
        filas = self._como("subjefe_tech", repositorio.equipos_configurables)
        self.assertEqual([(f["dispositivo"], f["variable"]) for f in filas],
                         [("caudalimetro", "caudal")])
        self._como("subjefe_tech", repositorio.configurar_variable, "caudal", 9, 16.5)
        self.assertEqual(self._rango("caudal"), (9, 16.5))
        # Gastado: ya no sale y no se puede repetir
        self.assertEqual(self._como("subjefe_tech", repositorio.equipos_configurables), [])
        self._rechaza(SIN_PERMISO, "subjefe_tech", repositorio.configurar_variable,
                      "caudal", 10, 14)
        self.assertEqual(self._rango("caudal"), (9, 16.5))

    def _caudal(self) -> dict:
        return next(l for l in self._como("cientifico1", repositorio.ultimas_lecturas)
                    if l["variable"] == "caudal")

    def test_los_umbrales_nuevos_cambian_el_estado(self):
        self._permiso("subjefe_tech", "caudalimetro", "jefesector_cien")
        # La última lectura queda por debajo del rango nuevo
        valor = float(self._caudal()["valor"])
        self._como("subjefe_tech", repositorio.configurar_variable, "caudal",
                   valor + 1, valor + 10)
        self.assertEqual(self._caudal()["estado"], "alarma")

    def test_valores_no_validos_no_gastan_el_permiso(self):
        self._permiso("subjefe_tech", "caudalimetro", "jefesector_cien")
        for minimo, maximo in ((15, 8), (10, 10)):
            with self.subTest(minimo=minimo, maximo=maximo):
                self._rechaza("El mínimo tiene que ser menor que el máximo", "subjefe_tech",
                              repositorio.configurar_variable, "caudal", minimo, maximo)
        self._rechaza("Variable no válida", "subjefe_tech", repositorio.configurar_variable,
                      "llama", 0, 1)
        self.assertTrue(self._como("subjefe_tech", repositorio.equipos_configurables))

    def test_bandas_y_velocidad_del_actuador(self):
        self._permiso("tech2", "turbina", "jefe_seg")
        filas = self._como("tech2", repositorio.equipos_configurables)
        self.assertEqual([(f["dispositivo"], f["max_normal"], f["max_restringida"],
                           f["velocidad"]) for f in filas if f["variable"] is None],
                         [("turbina", 70, 90, 2)])
        for bandas in ((95, 90, 2), (70, 101, 2), (70, 90, 0), (70, 90, 101)):
            with self.subTest(bandas=bandas):
                with self.assertRaises(ErrorRegla):
                    self._como("tech2", repositorio.configurar_actuador, "turbina", *bandas)
        self._como("tech2", repositorio.configurar_actuador, "turbina", 60, 80, 3)
        turbina = next(a for a in self._como("jefe_cien", repositorio.estado_actuadores)
                       if a["nombre"] == "turbina")
        self.assertEqual((turbina["max_normal"], turbina["max_restringida"],
                          turbina["velocidad"]), (60, 80, 3))
        self._rechaza(SIN_PERMISO, "tech2", repositorio.configurar_actuador,
                      "turbina", 70, 90, 2)

    def test_permiso_sin_empezar_de_otro_tipo_o_de_otro(self):
        self._permiso("subjefe_tech", "caudalimetro", "jefesector_cien", iniciar=False)
        self.assertEqual(self._como("subjefe_tech", repositorio.equipos_configurables), [])
        self._permiso("subjefe_tech", "caudalimetro", "jefesector_cien", tipo="mantenimiento")
        self.assertEqual(self._como("subjefe_tech", repositorio.equipos_configurables), [])
        self._permiso("subjefe_tech", "caudalimetro", "jefesector_cien")
        # El permiso es de subjefe_tech: ni jefe_tech ni tech1 lo usan
        for login in ("jefe_tech", "tech1"):
            with self.subTest(login=login):
                self._rechaza(SIN_PERMISO, login, repositorio.configurar_variable,
                              "caudal", 9, 16)

    def test_se_acaba_el_tiempo(self):
        self._permiso("subjefe_tech", "caudalimetro", "jefesector_cien")
        self._reloj(DURACION_MIN * 60 + 1, "tech")
        self._rechaza(SIN_PERMISO, "subjefe_tech", repositorio.configurar_variable,
                      "caudal", 9, 16)

    def test_otros_perfiles_no_pueden(self):
        # Solo a3i_tech tiene permiso para los procedimientos
        for login in ("jefe_cien", "jefe_seg"):
            with self.subTest(login=login), self.assertRaises(ErrorBaseDatos):
                self._como(login, repositorio.configurar_variable, "caudal", 9, 16)

    def test_el_cambio_queda_en_la_solicitud(self):
        id_solicitud = self._permiso("subjefe_tech", "caudalimetro", "jefesector_cien")
        self._como("subjefe_tech", repositorio.configurar_variable, "caudal", 9, 16)
        solicitud = next(s for s in self._como("subjefe_tech", repositorio.mis_solicitudes)
                         if s["id_solicitud"] == id_solicitud)
        self.assertEqual(solicitud["fase"], "cierre")
        self.assertEqual(self._como("subjefe_tech", repositorio.mis_permisos_activos), [])


class PruebasPantalla(unittest.TestCase):

    def test_boton_solo_en_el_panel_de_tech(self):
        for perfil, tiene in (("tech", True), ("cientificos", False), ("seguridad", False)):
            with self.subTest(perfil=perfil):
                ventana = VentanaPrincipal(perfil, "empleado")
                self.assertEqual(ventana.boton_configurar is not None, tiene)
                if tiene:
                    self.assertEqual(ventana.boton_configurar.text(), TEXTO_CONFIGURAR)
                    self.assertIs(ventana.boton_configurar.parentWidget(), ventana.panel)

    def test_dialogo_ensena_los_valores_de_lo_elegido(self):
        dialogo = DialogoConfiguracion(None, [VARIABLE, ACTUADOR])
        self.assertFalse(dialogo.caja_variable.isHidden())
        self.assertTrue(dialogo.caja_actuador.isHidden())
        self.assertEqual((dialogo.minimo.value(), dialogo.maximo.value()), (8, 15))
        dialogo.maximo.setValue(16)
        self.assertEqual(dialogo.valores(), (VARIABLE, {"minimo": 8, "maximo": 16}))
        dialogo.selector.setCurrentIndex(1)
        self.assertTrue(dialogo.caja_variable.isHidden())
        self.assertEqual(dialogo.valores(), (ACTUADOR, {"max_normal": 70, "max_restringida": 90,
                                                        "velocidad": 2}))

    def test_comprobar(self):
        self.assertEqual(comprobar(VARIABLE, {"minimo": 15, "maximo": 15}), MENSAJE_RANGO)
        self.assertIsNone(comprobar(VARIABLE, {"minimo": 8, "maximo": 15}))
        self.assertEqual(comprobar(ACTUADOR, {"max_normal": 91, "max_restringida": 90,
                                              "velocidad": 2}), MENSAJE_BANDAS)
        self.assertIsNone(comprobar(ACTUADOR, {"max_normal": 90, "max_restringida": 90,
                                               "velocidad": 2}))


class PruebasControlador(unittest.TestCase):

    def setUp(self):
        self.repositorio = mock.patch.object(controlador_configuracion, "repositorio").start()
        self.vista = mock.patch.object(controlador_configuracion, "configuracion").start()
        self.avisar = mock.patch.object(controlador_configuracion, "avisar").start()
        self.addCleanup(mock.patch.stopall)
        self.repositorio.equipos_configurables.return_value = [VARIABLE, ACTUADOR]
        self.controlador = ControladorConfiguracion(mock.Mock(), mock.Mock(), 4)

    def _mensaje(self) -> str:
        return self.avisar.call_args.args[1]

    def test_variable_y_actuador(self):
        self.vista.pedir_configuracion.return_value = (VARIABLE, {"minimo": 9, "maximo": 16})
        self.controlador.configurar()
        self.repositorio.configurar_variable.assert_called_once_with(4, "caudal", 9, 16)
        self.assertEqual(self._mensaje(), MENSAJE_HECHO)
        self.vista.pedir_configuracion.return_value = (
            ACTUADOR, {"max_normal": 60, "max_restringida": 80, "velocidad": 3})
        self.controlador.configurar()
        self.repositorio.configurar_actuador.assert_called_once_with(4, "turbina", 60, 80, 3)

    def test_sin_permisos_cancelar_y_errores(self):
        self.repositorio.equipos_configurables.return_value = []
        self.controlador.configurar()
        self.assertEqual(self._mensaje(), MENSAJE_SIN_PERMISO)
        self.vista.pedir_configuracion.assert_not_called()

        self.repositorio.equipos_configurables.return_value = [VARIABLE]
        self.vista.pedir_configuracion.return_value = None
        self.controlador.configurar()
        self.vista.pedir_configuracion.return_value = (VARIABLE, {"minimo": 16, "maximo": 9})
        self.controlador.configurar()
        self.assertEqual(self._mensaje(), MENSAJE_RANGO)
        self.repositorio.configurar_variable.assert_not_called()

        self.vista.pedir_configuracion.return_value = (VARIABLE, {"minimo": 9, "maximo": 16})
        self.repositorio.configurar_variable.side_effect = ErrorRegla(SIN_PERMISO)
        self.controlador.configurar()
        self.assertEqual(self._mensaje(), SIN_PERMISO)


if __name__ == "__main__":
    unittest.main()
