"""RF-093: pruebas de configuración de equipos y mantenimiento, con la BD y las pantallas.

HU-27: Tech cambia umbrales y bandas con un permiso de un solo uso, y el cambio se ve en
las pantallas y en las consignas. HU-28: el estado del equipo (mantenimiento, a revisar,
sin conexión) sale en las vistas de los tres perfiles.

Lo pedido y aprobado se confirma (Tech y el que aprueba usan conexiones distintas) y el
permiso se cierra al acabar; el resto va en una transacción que se deshace.

    python -m unittest -v tests.test_rf093_configuracion_mantenimiento
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app import config
from app.controller import controlador_configuracion
from app.controller.controlador_configuracion import (
    MENSAJE_HECHO,
    MENSAJE_SIN_PERMISO,
    ControladorConfiguracion,
)
from app.model import repositorio
from app.model.repositorio import ErrorRegla
from app.view.panel_equipos import PanelEquipos
from app.view.panel_planta import PanelPlanta
from app.view.panel_seguridad import PanelSeguridad
from tests.bd import LOGINS_PRUEBA, PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

PANEL = {"cientificos": PanelPlanta, "seguridad": PanelSeguridad, "tech": PanelEquipos}
DURACION_MIN = 30


@unittest.skipUnless(hay_bd() and config.DB_PASSWORD_SIMULADOR, "Sin BD o sin a3i_simulador")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        # Va antes del super: se ejecuta después de deshacer la transacción
        self.addCleanup(self._cerrar_permisos)
        self.permisos = []
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}
        # Paneles vivos hasta el final, si no Qt borra sus etiquetas
        self.vivos = []
        jefe = self._id("jefe_tech")
        with self._como("jefe_tech"):
            self.equipos = {d["nombre"]: (d["id_dispositivo"], s["id_sector"])
                            for s in repositorio.sectores(jefe)
                            for d in repositorio.dispositivos_sector(jefe, s["id_sector"])}

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _confirmar(self, login: str) -> None:
        usuario = config.USUARIOS_PERFIL[self.cuentas[login]["perfil"]][0]
        self.conexiones[usuario].commit()

    def _permiso(self, login: str, equipo: str, aprueba: str) -> int:
        """Pedido y aprobado (confirmado) y empezado (se deshace al acabar)."""
        id_dispositivo, id_sector = self.equipos[equipo]
        with self._como(login):
            id_solicitud = repositorio.crear_solicitud(
                self._id(login), "cambio_equipo", "normal", "Ajustar el equipo", id_sector,
                DURACION_MIN, id_dispositivo)
        self._confirmar(login)
        self.permisos.append((login, id_solicitud))
        with self._como(aprueba):
            repositorio.aprobar_solicitud(self._id(aprueba), id_solicitud)
        self._confirmar(aprueba)
        with self._como(login):
            repositorio.iniciar_permiso(self._id(login), id_solicitud)
        return id_solicitud

    def _cerrar_permisos(self) -> None:
        for login, id_solicitud in self.permisos:
            for funcion, argumentos in ((repositorio.iniciar_permiso, ()),
                                        (repositorio.cerrar_permiso, ("Prueba",))):
                try:
                    with self._como(login):
                        funcion(self._id(login), id_solicitud, *argumentos)
                except ErrorRegla:
                    pass

    def _panel(self, login: str):
        """El panel principal del usuario con los datos de ahora."""
        perfil = self.cuentas[login]["perfil"]
        panel = PANEL[perfil]("Panel")
        self.vivos.append(panel)
        with self._como(login):
            lecturas, _, equipos = repositorio.datos_panel(self._id(login))
        panel.mostrar_lecturas(lecturas)
        if perfil == "tech":
            panel.mostrar_equipos(equipos)
        return panel

    def _llama_en_cada_perfil(self) -> dict[str, str]:
        """Texto del estado del detector en el panel de cada perfil."""
        textos = {}
        for login in ("cientifico1", "seguridad1", "tech2"):
            panel = self._panel(login)
            tarjeta = panel.tarjetas["llama"] if isinstance(panel, PanelPlanta) else panel.llama
            textos[login] = tarjeta.equipo.text() if tarjeta.equipo.isVisibleTo(tarjeta) else ""
            if isinstance(panel, PanelEquipos):
                textos["tech2 equipos"] = panel.estados["detector_llama"].text()
        return textos

    def _configurar(self, login: str, fila_elegida: dict, valores: dict) -> str:
        """Pulsa «Configurar equipo» y acepta el diálogo con esos valores."""
        mensajes = []
        controlador = ControladorConfiguracion(mock.Mock(), mock.Mock(), self._id(login))
        with self._como(login), \
                mock.patch.object(controlador_configuracion.configuracion, "pedir_configuracion",
                                  side_effect=lambda _, filas: (
                                      next(f for f in filas if all(
                                          f[k] == v for k, v in fila_elegida.items())),
                                      valores)), \
                mock.patch.object(controlador_configuracion, "avisar",
                                  side_effect=lambda _, texto, **__: mensajes.append(texto)):
            controlador.configurar()
        return mensajes[-1]

    # HU-27

    def test_recorrido_del_cambio_de_umbrales(self):
        self.assertEqual(self._configurar("subjefe_tech", {"variable": "caudal"}, {}),
                         MENSAJE_SIN_PERMISO)
        self._permiso("subjefe_tech", "caudalimetro", "jefesector_cien")
        self.assertEqual(self._configurar("subjefe_tech", {"variable": "caudal"},
                                          {"minimo": 9, "maximo": 16}), MENSAJE_HECHO)
        # El científico ve el rango nuevo en su panel
        tarjeta = self._panel("cientifico1").tarjetas["caudal"]
        self.assertIn("Normal 9–16", tarjeta.detalle.text())
        # Un solo uso: el permiso ya no está activo y no se puede repetir
        with self._como("subjefe_tech"):
            self.assertEqual(repositorio.mis_permisos_activos(self._id("subjefe_tech")), [])
        self.assertEqual(self._configurar("subjefe_tech", {"variable": "caudal"},
                                          {"minimo": 10, "maximo": 14}), MENSAJE_SIN_PERMISO)

    def test_bandas_nuevas_en_las_consignas(self):
        self._permiso("subjefe_tech", "bomba_agua", "jefesector_cien")
        self.assertEqual(self._configurar(
            "subjefe_tech", {"dispositivo": "bomba_agua"},
            {"max_normal": 60, "max_restringida": 85, "velocidad": 5}), MENSAJE_HECHO)
        with self._como("cientifico1"):
            actuadores = repositorio.estado_actuadores(self._id("cientifico1"))
            bomba = next(a for a in actuadores if a["nombre"] == "bomba_agua")
            self.assertEqual((bomba["max_normal"], bomba["max_restringida"]), (60, 85))
            # 70 era normal (hasta 80) y ahora es restringida; 90 pasa a prohibida
            for consigna, mensaje in (
                    (70, "La banda restringida necesita una solicitud autorizada"),
                    (90, "Consigna en banda prohibida")):
                with self.subTest(consigna=consigna), self.assertRaises(ErrorRegla) as error:
                    repositorio.fijar_consigna(self._id("cientifico1"), "bomba_agua", consigna)
                self.assertEqual(str(error.exception), mensaje)

    def test_el_permiso_es_solo_para_su_equipo(self):
        self._permiso("tech2", "turbina", "jefe_seg")
        with self._como("tech2"):
            filas = repositorio.equipos_configurables(self._id("tech2"))
        self.assertEqual({f["dispositivo"] for f in filas}, {"turbina"})
        with self._como("tech2"), self.assertRaises(ErrorRegla):
            repositorio.configurar_variable(self._id("tech2"), "temperatura_interior", 35, 75)

    # HU-28 y estado de los equipos en todas las vistas

    def test_en_mantenimiento_en_todas_las_vistas(self):
        with self._como("tech2"):
            repositorio.cambiar_estado_llama(self._id("tech2"), "detector_llama",
                                             "mantenimiento", "Cambio de sensor")
        self.assertEqual(self._llama_en_cada_perfil(), {
            "cientifico1": "En mantenimiento", "seguridad1": "En mantenimiento",
            "tech2": "En mantenimiento", "tech2 equipos": "En mantenimiento"})

    def test_a_revisar_en_todas_las_vistas(self):
        with self._como("cientifico1"):
            repositorio.marcar_a_revisar(self._id("cientifico1"), "detector_llama",
                                         "Marca fuego sin humo")
        self.assertEqual(self._llama_en_cada_perfil(), {
            "cientifico1": "Equipo a revisar", "seguridad1": "Equipo a revisar",
            "tech2": "Equipo a revisar", "tech2 equipos": "A revisar"})

    def test_sin_conexion_en_todas_las_vistas(self):
        repositorio.insertar_lectura(
            next(v["id_variable"] for v in repositorio.variables_simulador()
                 if v["nombre"] == "llama"), 0)
        self.assertEqual(set(self._llama_en_cada_perfil().values()), {"", "Operativo"})
        for perfil in ("cientificos", "seguridad", "tech"):
            self._reloj(3600, perfil)
        self.assertEqual(self._llama_en_cada_perfil(), {
            "cientifico1": "Sin conexión", "seguridad1": "Sin conexión",
            "tech2": "Sin conexión", "tech2 equipos": "Sin conexión"})

    def test_del_mantenimiento_a_operativo(self):
        with self._como("tech2"):
            repositorio.cambiar_estado_llama(self._id("tech2"), "detector_llama",
                                             "mantenimiento", "Cambio de sensor")
            repositorio.cambiar_estado_llama(self._id("tech2"), "detector_llama",
                                             "operativo", "Sensor nuevo")
        # Con lecturas recientes vuelve a operativo y ya se puede marcar a revisar
        repositorio.insertar_lectura(
            next(v["id_variable"] for v in repositorio.variables_simulador()
                 if v["nombre"] == "llama"), 0)
        self.assertEqual(self._llama_en_cada_perfil()["tech2 equipos"], "Operativo")
        # Lo marca el mismo Tech: con otra conexión esperaría al bloqueo de la fila
        with self._como("tech2"):
            repositorio.marcar_a_revisar(self._id("tech2"), "detector_llama", "Revisión")
        self.assertEqual(self._llama_en_cada_perfil()["tech2 equipos"], "A revisar")


if __name__ == "__main__":
    unittest.main()
