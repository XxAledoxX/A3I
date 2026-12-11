"""RF-040: asignar, terminar, devolver y resolver alertas, y la solicitud ligada.

La alerta la crea el trigger en la conexión del simulador, y si esa transacción
no se confirma, los UPDATE de los jefes se quedan esperando. Por eso estas
pruebas confirman los cambios, como el simulador, y al acabar dejan la alerta
resuelta. La solicitud ligada sí se deshace.

    python -m unittest -v tests.test_rf040_gestion_alertas
"""

import unittest
from unittest import mock

from app import config
from app.model import repositorio
from app.model.repositorio import ErrorBaseDatos, ErrorRegla
from tests.bd import LOGINS_PRUEBA, _SinCerrar, hay_bd

VALOR_MALO = {"caudal": 5.0, "llama": 1}
VALOR_NORMAL = {"caudal": 11.0, "llama": 0}
# Quién la gestiona y a quién se asigna en cada variable
GESTOR = {"caudal": "jefesector_cien", "llama": "jefe_seg"}
ENCARGADO = {"caudal": "cientifico1", "llama": "seguridad1"}


@unittest.skipUnless(hay_bd() and config.DB_PASSWORD_SIMULADOR, "Sin BD o sin a3i_simulador")
class PruebasGestion(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cuentas = {login: repositorio.buscar_por_login(login) for login in LOGINS_PRUEBA}
        cls.ids = {v["nombre"]: v["id_variable"] for v in repositorio.variables_simulador()}

    def _id(self, login: str) -> int:
        return self.cuentas[login]["id_usuario"]

    def _como(self, login: str):
        return mock.patch.object(repositorio, "_perfil_conectado", self.cuentas[login]["perfil"])

    def _llamar(self, login: str, funcion, *argumentos):
        with self._como(login):
            return funcion(self._id(login), *argumentos)

    def _alerta(self, variable: str, login: str | None = None) -> dict | None:
        """La alerta activa de la variable, como la ve ese usuario."""
        login = login or GESTOR[variable]
        alertas = self._llamar(login, repositorio.alertas_usuario, 1)
        return next((a for a in alertas
                     if a["variable"] == variable and a["estado"] != "resuelta"), None)

    def _lectura(self, variable: str, valor) -> None:
        repositorio.insertar_lectura(self.ids[variable], valor)

    def _nueva(self, variable: str = "caudal") -> int:
        """Crea una alerta pendiente de la variable y deja cerrarla al acabar."""
        # Si quedó una de una prueba que falló, primero se cierra
        if self._alerta(variable):
            self._cerrar(variable)
        self._lectura(variable, VALOR_MALO[variable])
        self.addCleanup(self._cerrar, variable)
        alerta = self._alerta(variable)
        self.assertEqual(alerta["estado"], "pendiente")
        return alerta["id_alerta"]

    def _cerrar(self, variable: str) -> None:
        """Lleva la alerta activa hasta resuelta con los procedimientos de la app."""
        gestor, encargado = GESTOR[variable], ENCARGADO[variable]
        alerta = self._alerta(variable)
        if alerta is None:
            return
        id_alerta = alerta["id_alerta"]
        if alerta["estado"] == "pendiente":
            self._llamar(gestor, repositorio.asignar_alerta, id_alerta, self._id(encargado))
            alerta["estado"] = "en_curso"
        if alerta["estado"] == "en_curso":
            self._llamar(encargado, repositorio.terminar_alerta, id_alerta)
        self._lectura(variable, VALOR_NORMAL[variable])
        self._llamar(gestor, repositorio.resolver_alerta, id_alerta)

    def _asignada(self, variable: str = "caudal") -> int:
        id_alerta = self._nueva(variable)
        self._llamar(GESTOR[variable], repositorio.asignar_alerta, id_alerta,
                     self._id(ENCARGADO[variable]))
        return id_alerta

    def _por_revisar(self, variable: str = "caudal") -> int:
        id_alerta = self._asignada(variable)
        self._llamar(ENCARGADO[variable], repositorio.terminar_alerta, id_alerta)
        return id_alerta

    def _rechaza(self, mensaje: str, login: str, funcion, *argumentos) -> None:
        with self.assertRaises(ErrorRegla) as error:
            self._llamar(login, funcion, *argumentos)
        self.assertEqual(str(error.exception), mensaje)

    # Recorrido completo

    def test_recorrido_completo(self):
        id_alerta = self._nueva()
        jefe, empleado = "jefesector_cien", "cientifico1"
        self._llamar(jefe, repositorio.asignar_alerta, id_alerta, self._id(empleado))
        alerta = self._alerta("caudal")
        self.assertEqual((alerta["estado"], alerta["encargado"]),
                         ("en_curso", self.cuentas[empleado]["nombre"]))
        self.assertIsNotNone(alerta["fecha_asignacion"])

        self._llamar(empleado, repositorio.terminar_alerta, id_alerta)
        self.assertEqual(self._alerta("caudal")["estado"], "por_revisar")

        self._llamar(jefe, repositorio.devolver_alerta, id_alerta, "  Falta revisar el sensor ")
        alerta = self._alerta("caudal")
        self.assertEqual((alerta["estado"], alerta["motivo_devolucion"]),
                         ("en_curso", "Falta revisar el sensor"))

        self._llamar(empleado, repositorio.terminar_alerta, id_alerta)
        self._lectura("caudal", VALOR_NORMAL["caudal"])
        self._llamar(jefe, repositorio.resolver_alerta, id_alerta)
        self.assertIsNone(self._alerta("caudal"))
        resuelta = next(a for a in self._llamar(jefe, repositorio.alertas_usuario, 1)
                        if a["id_alerta"] == id_alerta)
        self.assertEqual((resuelta["estado"], resuelta["revisor"]),
                         ("resuelta", self.cuentas[jefe]["nombre"]))

    # Quién puede

    def test_quien_gestiona_el_caudal(self):
        self._nueva()
        for login, puede in (("jefesector_cien", 1), ("subjefe_cien", 1), ("jefe_cien", 1),
                             ("cientifico1", 0)):
            with self.subTest(login=login):
                self.assertEqual(self._alerta("caudal", login)["puede_gestionar"], puede)

    def test_empleados_asignables(self):
        id_alerta = self._nueva()
        empleados = self._llamar("jefe_cien", repositorio.empleados_asignables, id_alerta)
        # Del sector científico y de Científicos, sin Tech ni él mismo
        self.assertEqual({e["id_usuario"] for e in empleados},
                         {self._id("cientifico1"), self._id("jefesector_cien"),
                          self._id("subjefe_cien")})

    def test_no_se_asigna_fuera_del_sector_ni_a_tech(self):
        id_alerta = self._nueva()
        for login in ("cientifico2", "tech1", "subjefe_tech", "jefesector_cien"):
            with self.subTest(login=login):
                self._rechaza("No se le puede asignar a ese usuario", "jefesector_cien",
                              repositorio.asignar_alerta, id_alerta, self._id(login))

    def test_un_empleado_no_asigna(self):
        id_alerta = self._nueva()
        self._rechaza("No puedes gestionar esta alerta", "cientifico1",
                      repositorio.asignar_alerta, id_alerta, self._id("cientifico1"))
        self._rechaza("No puedes gestionar esta alerta", "cientifico1",
                      repositorio.empleados_asignables, id_alerta)

    def test_la_llama_solo_la_gestiona_seguridad(self):
        id_alerta = self._nueva("llama")
        self.assertEqual(self._alerta("llama", "jefe_seg")["puede_gestionar"], 1)
        self.assertEqual(self._alerta("llama", "jefe_cien")["puede_gestionar"], 0)
        self._rechaza("No puedes gestionar esta alerta", "jefe_cien",
                      repositorio.asignar_alerta, id_alerta, self._id("cientifico2"))
        empleados = self._llamar("jefe_seg", repositorio.empleados_asignables, id_alerta)
        self.assertTrue(all(self.cuentas[login]["perfil"] == "seguridad"
                            for login in LOGINS_PRUEBA
                            if self._id(login) in {e["id_usuario"] for e in empleados}))

    def test_tech_no_puede_nada(self):
        id_alerta = self._nueva()
        with self.assertRaises(ErrorBaseDatos):
            self._llamar("jefe_tech", repositorio.asignar_alerta, id_alerta, self._id("tech2"))

    def test_solo_el_encargado_termina(self):
        id_alerta = self._asignada()
        self._rechaza("Solo la puede terminar su encargado", "jefesector_cien",
                      repositorio.terminar_alerta, id_alerta)
        self.assertEqual(self._alerta("caudal", "cientifico1")["es_encargado"], 1)

    # Estados y reglas

    def test_no_se_asigna_dos_veces(self):
        id_alerta = self._asignada()
        self._rechaza("Solo se asignan las pendientes", "subjefe_cien",
                      repositorio.asignar_alerta, id_alerta, self._id("cientifico1"))

    def test_no_se_resuelve_sin_revisar(self):
        id_alerta = self._asignada()
        self._rechaza("La alerta no está por revisar", "jefesector_cien",
                      repositorio.resolver_alerta, id_alerta)

    def test_no_se_resuelve_fuera_de_rango(self):
        id_alerta = self._por_revisar()
        self._lectura("caudal", VALOR_MALO["caudal"])
        self.assertEqual(self._alerta("caudal")["ultima_normal"], 0)
        self._rechaza("La variable sigue fuera de rango", "jefesector_cien",
                      repositorio.resolver_alerta, id_alerta)
        # En aviso tampoco: no es una lectura normal
        self._lectura("caudal", 8.5)
        self._rechaza("La variable sigue fuera de rango", "jefesector_cien",
                      repositorio.resolver_alerta, id_alerta)

    def test_devolver_sin_motivo(self):
        id_alerta = self._por_revisar()
        for motivo in ("", "   ", None):
            with self.subTest(motivo=motivo):
                self._rechaza("El motivo es obligatorio", "jefesector_cien",
                              repositorio.devolver_alerta, id_alerta, motivo)

    def test_nadie_revisa_su_propio_trabajo(self):
        id_alerta = self._nueva()
        # El jefe de sector se la asigna al subjefe, que también gestiona
        self._llamar("jefesector_cien", repositorio.asignar_alerta, id_alerta,
                     self._id("subjefe_cien"))
        self._llamar("subjefe_cien", repositorio.terminar_alerta, id_alerta)
        self._lectura("caudal", VALOR_NORMAL["caudal"])
        self._rechaza("No puedes revisar tu propio trabajo", "subjefe_cien",
                      repositorio.resolver_alerta, id_alerta)
        self._llamar("jefesector_cien", repositorio.resolver_alerta, id_alerta)

    # Solicitud ligada

    def test_solicitud_ligada(self):
        id_alerta = self._asignada()
        perfil = config.USUARIOS_PERFIL["cientificos"]
        conexion = repositorio._conectar(*perfil)
        conexion.autocommit(False)
        try:
            with mock.patch.object(repositorio, "_conectar", return_value=_SinCerrar(conexion)):
                self._rechaza("Solo su encargado puede pedir una solicitud", "jefesector_cien",
                              repositorio.crear_solicitud_alerta, id_alerta, "alta", "x", 30)
                self._rechaza("El motivo es obligatorio", "cientifico1",
                              repositorio.crear_solicitud_alerta, id_alerta, "alta", " ", 30)
                id_solicitud = self._llamar("cientifico1", repositorio.crear_solicitud_alerta,
                                            id_alerta, "alta", "Revisar el caudalímetro", 30)
                solicitud = next(s for s in self._llamar("cientifico1",
                                                         repositorio.mis_solicitudes)
                                 if s["id_solicitud"] == id_solicitud)
            self.assertEqual((solicitud["tipo"], solicitud["dispositivo"], solicitud["estado"]),
                             ("revision", "caudalimetro", "pendiente"))
        finally:
            conexion.rollback()
            conexion.close()


if __name__ == "__main__":
    unittest.main()
