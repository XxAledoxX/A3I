"""RF-079: intentos de saltarse las reglas de solicitudes, aprobaciones y permisos.

Completan las pruebas de RF-075, RF-076 y RF-077 con lo que haría alguien que
quiere conseguir un permiso que no le toca. Usan la BD de prueba
(./db/reset_db.sh) y se saltan si MariaDB no está disponible. Van en una
transacción que se deshace al acabar. Todo se hace con usuarios de Seguridad,
para que vaya por la misma conexión.

    python -m unittest -v tests.test_rf079_abuso_solicitudes
"""

import unittest
from unittest import mock

from app import config
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from tests.bd import PruebaConTransaccion, hay_bd

INYECCION = "x'); UPDATE solicitud SET estado = 'aceptada'; -- "
# Lo deja db/015_permisos.sql
MOTIVO_EN_EJECUCION = "Permiso de prueba con el tiempo agotado"


@unittest.skipUnless(hay_bd(), "MariaDB no disponible")
class PruebasAbusoSolicitudes(PruebaConTransaccion):

    def setUp(self):
        super().setUp()
        self.cuentas = {login: repositorio.buscar_por_login(login)
                        for login in ("seguridad1", "jefesector_seg", "subjefe_seg", "jefe_seg")}
        with self._como("seguridad1"):
            self.sectores = {s["nombre"]: s["id_sector"]
                             for s in repositorio.sectores(self._id("seguridad1"))}

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _crear(self, motivo: str = "Prueba", duracion: int = 30, prioridad: str = "normal",
               id_sector: int | None = None, tipo: str = "acceso_sector",
               id_dispositivo: int | None = None) -> int:
        with self._como("seguridad1"):
            return repositorio.crear_solicitud(
                self._id("seguridad1"), tipo, prioridad, motivo,
                id_sector or self.sectores["critico"], duracion, id_dispositivo)

    def _aprobar(self, id_solicitud: int, login: str = "subjefe_seg", comentario: str = "") -> None:
        with self._como(login):
            repositorio.aprobar_solicitud(self._id(login), id_solicitud, comentario)

    def _permiso(self) -> int:
        id_solicitud = self._crear()
        self._aprobar(id_solicitud)
        return id_solicitud

    def _iniciar(self, id_solicitud: int) -> None:
        with self._como("seguridad1"):
            repositorio.iniciar_permiso(self._id("seguridad1"), id_solicitud)

    def _cerrar(self, id_solicitud: int, justificacion: str = "Hecho") -> None:
        with self._como("seguridad1"):
            repositorio.cerrar_permiso(self._id("seguridad1"), id_solicitud, justificacion)

    def _mias(self) -> dict[int, dict]:
        with self._como("seguridad1"):
            return {f["id_solicitud"]: f for f in repositorio.mis_solicitudes(self._id("seguridad1"))}

    def _bloquear(self, login: str) -> None:
        """Lo bloquea como en el login, con a3i_login y cinco fallos."""
        for _ in range(config.MAX_INTENTOS_FALLIDOS):
            repositorio.registrar_fallo(login, config.MAX_INTENTOS_FALLIDOS)

    def _error(self, funcion, *args) -> str:
        with self.assertRaises(ErrorRegla) as error:
            funcion(*args)
        return str(error.exception)

    # Crear con datos manipulados

    def test_valores_fuera_de_lo_que_ofrece_la_pantalla(self):
        casos = {
            "duración negativa": dict(duracion=-5),
            "duración enorme": dict(duracion=2**31 - 1),
            "prioridad inventada": dict(prioridad="urgente"),
            "sector que no existe": dict(id_sector=999999),
            "dispositivo que no existe": dict(tipo="revision", id_sector=self.sectores["general"],
                                              id_dispositivo=999999),
        }
        antes = self._mias()
        for nombre, caso in casos.items():
            with self.subTest(nombre), self.assertRaises(ErrorRegla):
                self._crear(**caso)
        self.assertEqual(self._mias(), antes)

    def test_motivo_demasiado_largo_no_se_recorta(self):
        antes = self._mias()
        with self.assertRaises(ErrorBaseDatos):
            self._crear(motivo="a" * 256)
        self.assertEqual(self._mias(), antes)

    def test_inyeccion_en_el_motivo_se_guarda_como_texto(self):
        antes = self._mias()
        id_solicitud = self._crear(motivo=INYECCION)
        despues = self._mias()
        self.assertEqual(despues[id_solicitud]["motivo"], INYECCION.strip())
        self.assertEqual(despues[id_solicitud]["estado"], "pendiente")
        for id_otra, fila in antes.items():
            self.assertEqual(despues[id_otra]["estado"], fila["estado"])

    # Aprobar sin poder

    def test_aprobador_bloqueado_no_aprueba(self):
        id_solicitud = self._crear()
        self._bloquear("subjefe_seg")
        self.assertEqual(self._error(self._aprobar, id_solicitud), "No autorizado")
        self.assertEqual(self._mias()[id_solicitud]["estado"], "pendiente")

    def test_rechazada_no_se_aprueba_despues(self):
        id_solicitud = self._crear()
        with self._como("subjefe_seg"):
            repositorio.rechazar_solicitud(self._id("subjefe_seg"), id_solicitud, "No")
        mensaje = self._error(self._aprobar, id_solicitud, "jefe_seg")
        self.assertEqual(mensaje, "La solicitud ya no está pendiente")
        self.assertEqual(self._mias()[id_solicitud]["estado"], "rechazada")

    def test_inyeccion_en_el_comentario_no_cambia_nada(self):
        id_solicitud = self._crear()
        otra = self._crear()
        self._aprobar(id_solicitud, comentario=INYECCION)
        self.assertEqual(self._mias()[otra]["estado"], "pendiente")

    @unittest.expectedFailure
    def test_no_se_aprueba_con_el_id_de_otro(self):
        # Riesgo conocido: el procedimiento se fía del id que le llega. seguridad1
        # usa el id de subjefe_seg desde a3i_seguridad. Queda documentado; se
        # decide cómo resolverlo en el Sprint 4
        id_solicitud = self._crear()
        with self._como("seguridad1"), self.assertRaises(ErrorRegla):
            repositorio.aprobar_solicitud(self._id("subjefe_seg"), id_solicitud)

    # Saltarse el ciclo del permiso

    def test_aceptada_no_se_cancela(self):
        id_solicitud = self._permiso()
        with self._como("seguridad1"), self.assertRaises(ErrorRegla) as error:
            repositorio.cancelar_solicitud(self._id("seguridad1"), id_solicitud)
        self.assertEqual(str(error.exception), "Solo se pueden cancelar las pendientes")

    def test_bloqueado_no_usa_sus_permisos(self):
        # Se bloquea antes de tocar sus solicitudes: si no, a3i_login espera a la
        # otra conexión. El permiso en ejecución lo deja el 015
        with self._como("seguridad1"):
            filas = repositorio.mis_solicitudes(self._id("seguridad1"))
        id_solicitud = next(f["id_solicitud"] for f in filas if f["motivo"] == MOTIVO_EN_EJECUCION)
        self._bloquear("seguridad1")
        with self._como("seguridad1"):
            self.assertEqual(repositorio.mis_permisos_activos(self._id("seguridad1")), [])
        self.assertEqual(self._error(self._cerrar, id_solicitud), "No autorizado")

    def test_no_se_cierra_dos_veces(self):
        id_solicitud = self._permiso()
        self._iniciar(id_solicitud)
        self._cerrar(id_solicitud)
        self.assertEqual(self._error(self._cerrar, id_solicitud, "Otra vez"),
                         "El permiso no está en ejecución")

    def test_no_se_inicia_una_rechazada(self):
        id_solicitud = self._crear()
        with self._como("subjefe_seg"):
            repositorio.rechazar_solicitud(self._id("subjefe_seg"), id_solicitud, "No")
        self.assertEqual(self._error(self._iniciar, id_solicitud), "La solicitud no está aceptada")

    def test_inyeccion_en_la_justificacion_se_guarda_como_texto(self):
        id_solicitud = self._permiso()
        otra = self._permiso()
        self._iniciar(id_solicitud)
        self._cerrar(id_solicitud, INYECCION)
        self.assertEqual(self._mias()[otra]["fase"], "autorizada")


if __name__ == "__main__":
    unittest.main()
