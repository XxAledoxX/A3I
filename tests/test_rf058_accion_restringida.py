"""RF-058: orden en la banda restringida con un permiso de un solo uso.

Las de BD usan la BD de prueba recién reseteada (./db/reset_db.sh), se saltan
si MariaDB no está disponible y van en una transacción que se deshace al
acabar. La hora se mueve con _reloj (SET timestamp en la sesión), sin esperar.
Las de la vista no usan BD y van con Qt sin pantalla.

    python -m unittest -v tests.test_rf058_accion_restringida
"""

import os
import unittest
from datetime import datetime
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from app.model import repositorio
from app.model.repositorio import ErrorRegla
from app.view.vista_actuadores import (
    MENSAJE_ESPERA,
    MENSAJE_MOVIMIENTO,
    MENSAJE_OTRO_PERMISO,
    MENSAJE_PROHIBIDA,
    MENSAJE_RESTRINGIDA,
    VistaActuadores,
    banda_con_permiso,
)
from app.view.vista_por_aprobar import VistaPorAprobar
from app.view.vista_solicitudes import MENSAJE_ACTUADOR, VistaSolicitudes, texto_dispositivo
from tests.bd import PruebaConTransaccion, hay_bd

app = QApplication.instance() or QApplication([])

# Valores de db/017_actuadores.sql
ESPERA_S = 20
DURACION_MIN = 30

MENSAJE_USADO = "El permiso ya se ha usado"


def _borrar(widget) -> None:
    widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasBD(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.ids = {login: repositorio.buscar_por_login(login)["id_usuario"]
                    for login in ("cientifico1", "cientifico2", "subjefe_cien", "jefe_cien")}
        parche = mock.patch.object(repositorio, "_perfil_conectado", "cientificos")
        parche.start()
        self.addCleanup(parche.stop)
        # jefe_cien puede manejar todos los actuadores de Científicos
        self.actuadores = {f["nombre"]: f["id_dispositivo"] for f in
                           repositorio.actuadores_restringibles(self.ids["jefe_cien"])}
        self._reloj(0)

    def _pedir(self, login: str = "cientifico1", nombre: str = "bomba_agua",
               consigna: int = 90) -> int:
        return repositorio.crear_accion_restringida(
            self.ids[login], self.actuadores[nombre], consigna, "normal", "Prueba",
            DURACION_MIN)

    def _permiso(self, login: str = "cientifico1", nombre: str = "bomba_agua",
                 consigna: int = 90, aprueba: str = "jefe_cien") -> int:
        """Pedida, aprobada e iniciada: lista para dar la orden."""
        id_solicitud = self._pedir(login, nombre, consigna)
        repositorio.aprobar_solicitud(self.ids[aprueba], id_solicitud)
        repositorio.iniciar_permiso(self.ids[login], id_solicitud)
        return id_solicitud

    def _fijar(self, consigna: int, login: str = "cientifico1",
               nombre: str = "bomba_agua") -> None:
        repositorio.fijar_consigna(self.ids[login], nombre, consigna)

    def _error(self, consigna: int, login: str = "cientifico1",
               nombre: str = "bomba_agua") -> str:
        with self.assertRaises(ErrorRegla) as error:
            self._fijar(consigna, login, nombre)
        return str(error.exception)

    def _actuador(self, nombre: str = "bomba_agua", login: str = "cientifico1") -> dict:
        filas = repositorio.estado_actuadores(self.ids[login])
        return next(f for f in filas if f["nombre"] == nombre)

    def _error_pedir(self, **argumentos) -> str:
        with self.assertRaises(ErrorRegla) as error:
            self._pedir(**argumentos)
        return str(error.exception)

    # Solicitud

    def test_solo_valores_de_la_banda_restringida(self):
        self.assertEqual(self._error_pedir(consigna=80), "En la banda normal no hace falta permiso")
        self.assertEqual(self._error_pedir(consigna=96), MENSAJE_PROHIBIDA)
        self.assertIsInstance(self._pedir(consigna=81), int)
        self.assertIsInstance(self._pedir(consigna=95), int)

    def test_actuador_sin_acceso(self):
        self.assertEqual(self._error_pedir(nombre="turbina", consigna=80),
                         "No puedes manejar este actuador")

    def test_queda_pendiente_con_su_actuador(self):
        id_solicitud = self._pedir()
        fila = next(f for f in repositorio.mis_solicitudes(self.ids["cientifico1"])
                    if f["id_solicitud"] == id_solicitud)
        self.assertEqual(fila["tipo"], "accion_restringida")
        self.assertEqual(fila["estado"], "pendiente")

    def test_crear_solicitud_sigue_sin_admitirla(self):
        with self.assertRaises(ErrorRegla):
            repositorio.crear_solicitud(self.ids["cientifico1"], "accion_restringida", "normal",
                                        "Prueba", 1, DURACION_MIN, self.actuadores["bomba_agua"])

    def test_nadie_aprueba_la_suya(self):
        id_solicitud = self._pedir(login="jefe_cien")
        with self.assertRaises(ErrorRegla):
            repositorio.aprobar_solicitud(self.ids["jefe_cien"], id_solicitud)

    def test_la_aprueban_jefe_y_subjefe_de_perfil(self):
        for aprueba in ("jefe_cien", "subjefe_cien"):
            with self.subTest(aprueba=aprueba):
                id_solicitud = self._pedir()
                pendientes = [f["id_solicitud"] for f in
                              repositorio.por_aprobar(self.ids[aprueba])]
                self.assertIn(id_solicitud, pendientes)
                repositorio.aprobar_solicitud(self.ids[aprueba], id_solicitud)

    def test_el_subjefe_no_aprueba_un_sector_que_no_ve(self):
        id_solicitud = self._pedir(login="cientifico2", nombre="turbina", consigna=80)
        pendientes = [f["id_solicitud"] for f in repositorio.por_aprobar(self.ids["subjefe_cien"])]
        self.assertNotIn(id_solicitud, pendientes)
        with self.assertRaises(ErrorRegla):
            repositorio.aprobar_solicitud(self.ids["subjefe_cien"], id_solicitud)
        repositorio.aprobar_solicitud(self.ids["jefe_cien"], id_solicitud)

    def test_la_consigna_sale_en_por_aprobar_y_mis_solicitudes(self):
        restringida = self._pedir(consigna=90)
        id_sector = next(f["id_sector"] for f in repositorio.sectores(self.ids["cientifico1"])
                         if f["nombre"] == "cientifico")
        revision = repositorio.crear_solicitud(
            self.ids["cientifico1"], "revision", "normal", "Prueba", id_sector, DURACION_MIN,
            self.actuadores["bomba_agua"])

        mias = {f["id_solicitud"]: f for f in repositorio.mis_solicitudes(self.ids["cientifico1"])}
        self.assertEqual(mias[restringida]["consigna"], 90)
        self.assertIsNone(mias[revision]["consigna"])

        pendientes = {f["id_solicitud"]: f for f in repositorio.por_aprobar(self.ids["jefe_cien"])}
        self.assertEqual(pendientes[restringida]["consigna"], 90)
        # La revisión del sector científico la decide su jefe de sector
        jefe_sector = repositorio.buscar_por_login("jefesector_cien")["id_usuario"]
        pendientes = {f["id_solicitud"]: f for f in repositorio.por_aprobar(jefe_sector)}
        self.assertIsNone(pendientes[revision]["consigna"])

    # Orden

    def test_sin_permiso(self):
        self.assertEqual(self._error(90), MENSAJE_RESTRINGIDA)

    def test_aceptado_pero_sin_iniciar(self):
        id_solicitud = self._pedir()
        repositorio.aprobar_solicitud(self.ids["jefe_cien"], id_solicitud)
        self.assertEqual(self._error(90), MENSAJE_RESTRINGIDA)

    def test_valor_exacto_aceptado_y_usado(self):
        self._permiso()
        self._fijar(90)
        fila = self._actuador()
        self.assertEqual(fila["consigna"], 90)
        self.assertEqual(fila["movimiento"], "en_movimiento")
        self.assertIsNone(fila["consigna_autorizada"])

    def test_el_mismo_otra_vez(self):
        self._permiso()
        self._fijar(90)
        self._reloj(ESPERA_S + 1)
        self.assertEqual(self._error(90), MENSAJE_USADO)

    def test_otro_valor(self):
        self._permiso()
        self.assertEqual(self._error(85), MENSAJE_OTRO_PERMISO.format(90))
        # El rechazo no gasta el permiso
        self.assertEqual(self._actuador()["consigna_autorizada"], 90)

    def test_permiso_de_otro_usuario(self):
        self._permiso(login="jefe_cien", aprueba="subjefe_cien")
        self.assertEqual(self._error(90), MENSAJE_RESTRINGIDA)
        self._fijar(90, login="jefe_cien")

    def test_permiso_de_otro_actuador(self):
        self._permiso(nombre="humidificador", consigna=70)
        self.assertEqual(self._error(90), MENSAJE_RESTRINGIDA)
        self._fijar(70, nombre="humidificador")

    def test_tiempo_agotado(self):
        self._permiso()
        self._reloj(DURACION_MIN * 60 - 1)
        self.assertEqual(self._actuador()["consigna_autorizada"], 90)
        self._reloj(DURACION_MIN * 60)
        self.assertEqual(self._error(90), MENSAJE_RESTRINGIDA)

    def test_la_prohibida_sigue_rechazada(self):
        self._permiso(consigna=95)
        self.assertEqual(self._error(96), MENSAJE_PROHIBIDA)

    def test_con_permiso_vale_el_movimiento(self):
        self._permiso()
        self._fijar(self._actuador()["posicion"] + 10)
        self._reloj(ESPERA_S + 1)
        self.assertEqual(self._error(90), MENSAJE_MOVIMIENTO)
        self.assertEqual(self._actuador()["consigna_autorizada"], 90)

    def test_con_permiso_vale_la_espera(self):
        self._permiso()
        self._fijar(self._actuador()["posicion"])
        self._reloj(5)
        self.assertEqual(self._error(90), MENSAJE_ESPERA.format(ESPERA_S - 5))
        self.assertEqual(self._actuador()["consigna_autorizada"], 90)
        self._reloj(ESPERA_S)
        self._fijar(90)

    # estado_actuadores

    def test_consigna_autorizada(self):
        self.assertIsNone(self._actuador()["consigna_autorizada"])
        self._permiso()
        self.assertEqual(self._actuador()["consigna_autorizada"], 90)
        self.assertIsNone(self._actuador("humidificador")["consigna_autorizada"])

    def test_consigna_autorizada_caducada(self):
        self._permiso()
        self._reloj(DURACION_MIN * 60)
        self.assertIsNone(self._actuador()["consigna_autorizada"])

    def test_consigna_autorizada_solo_del_que_la_pidio(self):
        self._permiso(login="jefe_cien", aprueba="subjefe_cien")
        self.assertIsNone(self._actuador()["consigna_autorizada"])
        self.assertEqual(self._actuador(login="jefe_cien")["consigna_autorizada"], 90)


class PruebasBandaConPermiso(unittest.TestCase):
    def test_casos(self):
        casos = [
            # (banda, elegida, autorizada) → banda para el aviso y el envío
            (("restringida", 90, 90), "normal"),
            (("restringida", 85, 90), "restringida"),
            (("restringida", 90, None), "restringida"),
            (("prohibida", 96, 96), "prohibida"),
            (("normal", 50, 90), "normal"),
        ]
        for argumentos, esperado in casos:
            with self.subTest(argumentos=argumentos):
                self.assertEqual(banda_con_permiso(*argumentos), esperado)


def actuador(nombre: str = "bomba_agua", autorizada: int | None = 90) -> dict:
    return {"nombre": nombre, "sector": "cientifico", "posicion": 40, "consigna": 40,
            "movimiento": "inmovil", "estado": "operativo", "velocidad": 10,
            "max_normal": 80 if nombre == "bomba_agua" else 60,
            "max_restringida": 95 if nombre == "bomba_agua" else 85,
            "espera_restante_s": 0, "consigna_autorizada": autorizada}


class PruebasTarjeta(unittest.TestCase):
    def setUp(self):
        self.vista = VistaActuadores("Actuadores")
        self.addCleanup(_borrar, self.vista)
        self.preguntas: list[str] = []
        self.vista.confirmar = lambda pregunta: self.preguntas.append(pregunta) or True
        self.pedidas: list[tuple] = []
        self.vista.consigna_pedida.connect(lambda n, v: self.pedidas.append((n, v)))
        self.vista.pedir_contrasena = lambda pregunta: self.preguntas.append(pregunta) or "secreta"
        self.vista.consigna_restringida_pedida.connect(
            lambda n, v, _contrasena: self.pedidas.append((n, v)))
        self.vista.show()

    def _tarjeta(self, datos: dict, valor: int):
        self.vista.mostrar_actuadores([datos])
        tarjeta = self.vista.tarjetas[datos["nombre"]]
        tarjeta.indicador.rueda.setValue(valor)
        return tarjeta

    def _enviar(self, tarjeta) -> None:
        tarjeta.enviar.click()

    def test_pastilla_con_permiso(self):
        tarjeta = self._tarjeta(actuador(), 40)
        self.assertTrue(tarjeta.permiso.isVisible())
        self.assertEqual(tarjeta.permiso.text(), "Permiso para 90 %")

    def test_sin_permiso_no_hay_pastilla(self):
        tarjeta = self._tarjeta(actuador(autorizada=None), 40)
        self.assertFalse(tarjeta.permiso.isVisible())

    def test_la_pastilla_se_va_al_usarlo(self):
        tarjeta = self._tarjeta(actuador(), 40)
        self.vista.mostrar_actuadores([actuador(autorizada=None)])
        self.assertFalse(tarjeta.permiso.isVisible())

    def test_valor_autorizado(self):
        tarjeta = self._tarjeta(actuador(), 90)
        self.assertEqual(tarjeta.aviso.text(), "Sin enviar")
        self._enviar(tarjeta)
        self.assertEqual(self.preguntas,
                         ["¿Poner la bomba de agua al 90 %? Se usará tu permiso."])
        self.assertEqual(self.pedidas, [("bomba_agua", 90)])

    def test_otro_valor_con_permiso(self):
        tarjeta = self._tarjeta(actuador(), 85)
        self.assertEqual(tarjeta.aviso.text(), "Restringida")
        self._enviar(tarjeta)
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_OTRO_PERMISO.format(90))
        self.assertEqual(self.pedidas, [])

    def test_restringida_sin_permiso(self):
        tarjeta = self._tarjeta(actuador("humidificador", None), 75)
        self.assertEqual(tarjeta.aviso.text(), "Restringida")
        self._enviar(tarjeta)
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_RESTRINGIDA)
        self.assertEqual(self.pedidas, [])

    def test_prohibida_con_permiso(self):
        tarjeta = self._tarjeta(actuador(), 96)
        self.assertEqual(tarjeta.aviso.text(), "Prohibida")
        self._enviar(tarjeta)
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_PROHIBIDA)

    def test_normal_con_permiso_no_lo_menciona(self):
        tarjeta = self._tarjeta(actuador(), 70)
        self._enviar(tarjeta)
        self.assertEqual(self.preguntas, ["¿Poner la bomba de agua al 70 %?"])

    def test_con_permiso_vale_el_movimiento(self):
        tarjeta = self._tarjeta(dict(actuador(), consigna=60, movimiento="en_movimiento"), 90)
        self.assertEqual(tarjeta.aviso.text(), "Espera a que pare")
        self._enviar(tarjeta)
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_MOVIMIENTO)
        self.assertEqual(self.pedidas, [])

    def test_con_permiso_vale_la_espera(self):
        tarjeta = self._tarjeta(dict(actuador(), espera_restante_s=12), 90)
        self.assertEqual(tarjeta.aviso.text(), "Espera 12 s")
        self._enviar(tarjeta)
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_ESPERA.format(12))


class PruebasFormulario(unittest.TestCase):
    def setUp(self):
        self.vista = VistaSolicitudes("Mis solicitudes", "cientificos")
        self.addCleanup(_borrar, self.vista)
        self.vista.show()
        self.pedidas_lista: list[bool] = []
        self.vista.actuadores_pedidos.connect(lambda: self.pedidas_lista.append(True))
        self.enviadas: list[tuple] = []
        self.vista.accion_restringida_pedida.connect(lambda *a: self.enviadas.append(a))

    def _elegir_tipo(self, tipo: str) -> None:
        self.vista.selector_tipo.setCurrentIndex(self.vista.selector_tipo.findData(tipo))

    def _con_actuadores(self) -> None:
        self._elegir_tipo("accion_restringida")
        self.vista.poner_actuadores([
            {"id_dispositivo": 7, "nombre": "bomba_agua", "max_normal": 80, "max_restringida": 95},
            {"id_dispositivo": 8, "nombre": "humidificador", "max_normal": 60,
             "max_restringida": 85},
        ])

    def test_solo_para_cientificos(self):
        for perfil, esta in (("cientificos", True), ("seguridad", False), ("tech", False)):
            with self.subTest(perfil=perfil):
                vista = VistaSolicitudes("Mis solicitudes", perfil)
                self.addCleanup(_borrar, vista)
                self.assertEqual(vista.selector_tipo.findData("accion_restringida") >= 0, esta)

    def test_al_elegirla_pide_los_actuadores(self):
        self.assertFalse(self.vista.consigna.isVisible())
        self._elegir_tipo("accion_restringida")
        self.assertEqual(self.pedidas_lista, [True])
        self.assertFalse(self.vista.selector_sector.isEnabled())
        self.assertTrue(self.vista.consigna.isVisible())

    def test_consigna_limitada_a_la_banda_restringida(self):
        self._con_actuadores()
        self.assertFalse(self.vista.consigna.isEnabled())
        for indice, (minimo, maximo) in ((1, (81, 95)), (2, (61, 85))):
            with self.subTest(indice=indice):
                self.vista.selector_dispositivo.setCurrentIndex(indice)
                self.assertTrue(self.vista.consigna.isEnabled())
                self.assertEqual((self.vista.consigna.minimum(), self.vista.consigna.maximum()),
                                 (minimo, maximo))

    def test_envia_con_la_consigna(self):
        self._con_actuadores()
        self.vista.selector_dispositivo.setCurrentIndex(1)
        self.vista.consigna.setValue(90)
        self.vista.motivo.setText("Riego extra")
        self.vista.pedir_envio()
        prioridad = self.vista.selector_prioridad.currentData()
        self.assertEqual(self.enviadas,
                         [(prioridad, "Riego extra", self.vista.duracion.value(), 7, 90)])

    def test_sin_actuador(self):
        self._con_actuadores()
        self.vista.pedir_envio()
        self.assertEqual(self.vista.mensaje.text(), MENSAJE_ACTUADOR)
        self.assertEqual(self.enviadas, [])

    def test_otro_tipo_lo_deja_como_estaba(self):
        self._con_actuadores()
        self._elegir_tipo("revision")
        self.assertTrue(self.vista.selector_sector.isEnabled())
        self.assertFalse(self.vista.consigna.isVisible())
        self.assertEqual(self.vista.selector_dispositivo.count(), 1)


class PruebasConsignaVisible(unittest.TestCase):
    """Quien aprueba y quien pide ven la consigna en la columna Dispositivo."""

    FILA = {"id_solicitud": 1, "tipo": "accion_restringida", "prioridad": "normal",
            "estado": "pendiente", "fase": None, "solicitante": "Lucía Herrera",
            "sector": "cientifico", "dispositivo": "bomba_agua", "consigna": 90,
            "motivo": "Prueba", "duracion_min": 30, "aprobaciones": 0,
            "fecha_creacion": datetime(2026, 12, 9, 10, 0)}

    def test_texto_dispositivo(self):
        casos = [
            (("bomba_agua", 90), "Bomba de agua · 90 %"),
            (("bomba_agua", None), "Bomba de agua"),
            ((None, None), "—"),
        ]
        for entrada, esperado in casos:
            with self.subTest(entrada=entrada):
                self.assertEqual(texto_dispositivo(*entrada), esperado)

    def test_por_aprobar_ensena_la_consigna(self):
        vista = VistaPorAprobar("Por aprobar")
        self.addCleanup(_borrar, vista)
        vista.mostrar_solicitudes([self.FILA])
        self.assertEqual(vista.tabla.item(0, 5).text(), "Bomba de agua · 90 %")

    def test_mis_solicitudes_ensena_la_consigna(self):
        vista = VistaSolicitudes("Mis solicitudes", "cientificos")
        self.addCleanup(_borrar, vista)
        vista.mostrar_solicitudes([self.FILA])
        self.assertEqual(vista.tabla.item(0, 2).text(), "Bomba de agua · 90 %")


if __name__ == "__main__":
    unittest.main()
