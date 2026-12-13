"""Consultas a la base de datos. Todo el SQL de la aplicación va aquí.

Los valores nunca se introducen en el SQL: van con %s y se pasan aparte
en una tupla, y PyMySQL los escapa.

    _consultar_uno("SELECT ... WHERE login = %s", (login,))

- Nada de f-strings, +, % ni .format() para construir el SQL.
- Con un solo valor la tupla lleva coma: (login,).
- Un % que forme parte del SQL se escribe %%.
- LIKE: el comodín va en el valor, ("%" + texto + "%",).
- IN: un %s por valor, ", ".join(["%s"] * len(valores)).
- Los nombres de tabla o columna no se pueden pasar con %s. Si tienen que
  cambiar, se eligen de una lista fija escrita en el código.
- La app solo ejecuta procedimientos (CALL), con el usuario de BD del login
  o el del perfil (RF-013). Un procedimiento nuevo necesita su GRANT EXECUTE
  en su script de db/ (como los de 007_control_acceso.sql).
"""

from datetime import datetime

import pymysql
from pymysql.cursors import DictCursor

from app import config

# Usuario y contraseña de BD con los que conectarse
Credenciales = tuple[str, str]

# Perfil con el que se inició sesión; None si no hay sesión
_perfil_conectado: str | None = None


class ErrorBaseDatos(Exception):
    pass


class ErrorRegla(ErrorBaseDatos):
    """La BD ha rechazado la operación por una regla; el mensaje es el de la BD."""


# Error de MariaDB cuando un procedimiento hace SIGNAL
ERROR_SIGNAL = 1644


def _error(error: pymysql.Error, mensaje: str) -> ErrorBaseDatos:
    """ErrorRegla con el mensaje de la BD si fue un SIGNAL; si no, ErrorBaseDatos."""
    if error.args and error.args[0] == ERROR_SIGNAL:
        return ErrorRegla(error.args[1])
    return ErrorBaseDatos(mensaje)


def _conectar(usuario: str, contrasena: str) -> pymysql.connections.Connection:
    try:
        return pymysql.connect(
            host=config.DB_HOST,
            port=config.DB_PORT,
            user=usuario,
            password=contrasena,
            database=config.DB_NAME,
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=True,
            connect_timeout=5,
            # Siempre cifrado: se comprueba que el certificado del servidor lo firma
            # nuestra CA y que es para el host al que nos conectamos
            ssl_ca=config.DB_SSL_CA,
            ssl_verify_cert=True,
            ssl_verify_identity=True,
        )
    except OSError as error:
        # Sin el archivo de la CA (o con uno roto) no se puede conectar
        raise ErrorBaseDatos("Error al conectar con la base de datos") from error


def _comprobar_parametros(parametros: tuple) -> None:
    if not isinstance(parametros, tuple):
        raise TypeError("Los parámetros de la consulta deben ser una tupla")


def _consultar_uno(sql: str, parametros: tuple,
                   credenciales: Credenciales) -> dict | None:
    _comprobar_parametros(parametros)
    try:
        with _conectar(*credenciales) as conexion, conexion.cursor() as cursor:
            cursor.execute(sql, parametros)
            return cursor.fetchone()
    except pymysql.Error as error:
        raise _error(error, "Error al consultar la base de datos") from error


def _consultar_todos(sql: str, parametros: tuple,
                     credenciales: Credenciales) -> list[dict]:
    _comprobar_parametros(parametros)
    try:
        with _conectar(*credenciales) as conexion, conexion.cursor() as cursor:
            cursor.execute(sql, parametros)
            return list(cursor.fetchall())
    except pymysql.Error as error:
        raise _error(error, "Error al consultar la base de datos") from error


def _ejecutar(sql: str, parametros: tuple,
              credenciales: Credenciales) -> None:
    _comprobar_parametros(parametros)
    try:
        with _conectar(*credenciales) as conexion, conexion.cursor() as cursor:
            cursor.execute(sql, parametros)
    except pymysql.Error as error:
        raise _error(error, "Error al modificar la base de datos") from error


def _credenciales_login() -> Credenciales:
    return config.DB_USUARIO_LOGIN, config.DB_PASSWORD_LOGIN


def _credenciales_perfil() -> Credenciales:
    """Usuario de BD del perfil de la sesión, para las consultas de datos."""
    if _perfil_conectado is None:
        raise ErrorBaseDatos("No hay ninguna sesión iniciada")
    return config.USUARIOS_PERFIL[_perfil_conectado]


def conectar_perfil(perfil: str) -> None:
    """Tras el login, las consultas de datos pasan al usuario de BD del perfil."""
    global _perfil_conectado
    usuario, contrasena = config.USUARIOS_PERFIL[perfil]
    try:
        _conectar(usuario, contrasena).close()
    except pymysql.Error as error:
        raise ErrorBaseDatos("Error al conectar con la base de datos") from error
    _perfil_conectado = perfil


def desconectar_perfil() -> None:
    global _perfil_conectado
    _perfil_conectado = None


# Login, con a3i_login

def buscar_por_login(login: str) -> dict | None:
    return _consultar_uno("CALL buscar_usuario(%s)", (login,), _credenciales_login())


def actualizar_intentos(id_usuario: int, intentos: int) -> None:
    _ejecutar(
        "CALL actualizar_intentos(%s, %s)", (id_usuario, intentos), _credenciales_login()
    )


def registrar_fallo(login: str, max_intentos: int) -> None:
    """Suma un intento fallido y bloquea la cuenta al llegar al máximo."""
    _ejecutar("CALL registrar_fallo(%s, %s)", (login, max_intentos), _credenciales_login())


def actualizar_hash(id_usuario: int, nuevo_hash: str) -> None:
    _ejecutar(
        "CALL actualizar_hash(%s, %s)", (id_usuario, nuevo_hash), _credenciales_login()
    )


# Datos del panel, con el usuario de BD del perfil

def ultimas_lecturas(id_usuario: int) -> list[dict]:
    return _consultar_todos(
        "CALL ultimas_lecturas(%s)", (id_usuario,), _credenciales_perfil()
    )


def estado_actuadores(id_usuario: int) -> list[dict]:
    return _consultar_todos(
        "CALL estado_actuadores(%s)", (id_usuario,), _credenciales_perfil()
    )


def estado_equipos(id_usuario: int) -> list[dict]:
    return _consultar_todos(
        "CALL estado_equipos(%s)", (id_usuario,), _credenciales_perfil()
    )


def datos_panel(id_usuario: int) -> tuple[list[dict], list[dict], list[dict]]:
    """Lo que pide el panel en cada refresco: lecturas, actuadores y equipos."""
    return (
        ultimas_lecturas(id_usuario),
        estado_actuadores(id_usuario),
        estado_equipos(id_usuario),
    )


def historico_lecturas(id_usuario: int, variable: str, desde: datetime,
                       hasta: datetime,
                       puntos: int = config.PUNTOS_HISTORICO) -> list[dict]:
    """Lecturas de una variable entre dos fechas, agrupadas en tramos."""
    return _consultar_todos(
        "CALL historico_lecturas(%s, %s, %s, %s, %s)",
        (id_usuario, variable, desde, hasta, puntos),
        _credenciales_perfil(),
    )



def alertas_usuario(id_usuario: int,
                    horas: int = config.HORAS_ALERTAS_RESUELTAS) -> list[dict]:
    """Alertas activas que ve el usuario y las resueltas en las últimas horas."""
    return _consultar_todos(
        "CALL alertas_usuario(%s, %s)", (id_usuario, horas), _credenciales_perfil()
    )


# Gestión de alertas (RF-040), con el usuario de BD del perfil. Si no se
# cumple una regla, llega como ErrorRegla

def empleados_asignables(id_usuario: int, id_alerta: int) -> list[dict]:
    """A quién puede asignar la alerta el usuario."""
    return _consultar_todos(
        "CALL empleados_asignables(%s, %s)", (id_usuario, id_alerta), _credenciales_perfil()
    )


def asignar_alerta(id_usuario: int, id_alerta: int, id_encargado: int) -> None:
    _ejecutar(
        "CALL asignar_alerta(%s, %s, %s)", (id_usuario, id_alerta, id_encargado),
        _credenciales_perfil(),
    )


def terminar_alerta(id_usuario: int, id_alerta: int) -> None:
    _ejecutar(
        "CALL terminar_alerta(%s, %s)", (id_usuario, id_alerta), _credenciales_perfil()
    )


def devolver_alerta(id_usuario: int, id_alerta: int, motivo: str) -> None:
    _ejecutar(
        "CALL devolver_alerta(%s, %s, %s)", (id_usuario, id_alerta, motivo),
        _credenciales_perfil(),
    )


def resolver_alerta(id_usuario: int, id_alerta: int) -> None:
    _ejecutar(
        "CALL resolver_alerta(%s, %s)", (id_usuario, id_alerta), _credenciales_perfil()
    )


def crear_solicitud_alerta(id_usuario: int, id_alerta: int, prioridad: str, motivo: str,
                           duracion_min: int) -> int:
    """Solicitud de revisión del sensor de la alerta, ligada a ella. Devuelve su id."""
    fila = _consultar_uno(
        "CALL crear_solicitud_alerta(%s, %s, %s, %s, %s)",
        (id_usuario, id_alerta, prioridad, motivo, duracion_min),
        _credenciales_perfil(),
    )
    return fila["id_solicitud"]


# Excepción de Tech con el detector de llama (RF-043), con a3i_tech

def cambiar_estado_llama(id_usuario: int, dispositivo: str, estado: str, motivo: str) -> None:
    """Mantenimiento u operativo sin solicitud; la BD comprueba quién puede."""
    _ejecutar(
        "CALL cambiar_estado_llama(%s, %s, %s, %s)", (id_usuario, dispositivo, estado, motivo),
        _credenciales_perfil(),
    )


# Fuego por sector (RF-042), con el usuario de BD del perfil

def fuego_sectores(id_usuario: int) -> list[dict]:
    """Cada sector con detector de llama y si su última lectura es fuego."""
    return _consultar_todos(
        "CALL fuego_sectores(%s)", (id_usuario,), _credenciales_perfil()
    )


# Estado de los equipos (RF-048 a RF-052), con el usuario de BD del perfil

def equipos_revisables(id_usuario: int) -> list[dict]:
    """Equipos que el usuario puede marcar «a revisar», con su estado."""
    return _consultar_todos(
        "CALL equipos_revisables(%s)", (id_usuario,), _credenciales_perfil()
    )


def marcar_a_revisar(id_usuario: int, dispositivo: str, motivo: str) -> int:
    """Marca el equipo y crea la solicitud de revisión. Devuelve su id."""
    fila = _consultar_uno(
        "CALL marcar_a_revisar(%s, %s, %s)", (id_usuario, dispositivo, motivo),
        _credenciales_perfil(),
    )
    return fila["id_solicitud"]


# Configuración de los equipos (RF-091), con a3i_tech

def equipos_configurables(id_usuario: int) -> list[dict]:
    """Variables y actuadores con un permiso de cambio en marcha, con sus valores."""
    return _consultar_todos(
        "CALL equipos_configurables(%s)", (id_usuario,), _credenciales_perfil()
    )


def configurar_variable(id_usuario: int, variable: str, minimo: float, maximo: float) -> None:
    _ejecutar(
        "CALL configurar_variable(%s, %s, %s, %s)", (id_usuario, variable, minimo, maximo),
        _credenciales_perfil(),
    )


def configurar_actuador(id_usuario: int, dispositivo: str, max_normal: int,
                        max_restringida: int, velocidad: int) -> None:
    _ejecutar(
        "CALL configurar_actuador(%s, %s, %s, %s, %s)",
        (id_usuario, dispositivo, max_normal, max_restringida, velocidad),
        _credenciales_perfil(),
    )


# Avisos (RF-006), con el usuario de BD del perfil

def mis_notificaciones(id_usuario: int) -> list[dict]:
    """Avisos sin leer del usuario, el más reciente primero."""
    return _consultar_todos(
        "CALL mis_notificaciones(%s)", (id_usuario,), _credenciales_perfil()
    )


def marcar_notificacion_leida(id_usuario: int, id_notificacion: int) -> None:
    _ejecutar(
        "CALL marcar_notificacion_leida(%s, %s)",
        (id_usuario, id_notificacion),
        _credenciales_perfil(),
    )


# Solicitudes, con el usuario de BD del perfil. Las reglas las comprueba la BD
# y, si no se cumplen, llegan como ErrorRegla

def crear_solicitud(id_usuario: int, tipo: str, prioridad: str, motivo: str,
                    id_sector: int, duracion_min: int,
                    id_dispositivo: int | None) -> int:
    """Crea una solicitud pendiente y devuelve su id."""
    fila = _consultar_uno(
        "CALL crear_solicitud(%s, %s, %s, %s, %s, %s, %s)",
        (id_usuario, tipo, prioridad, motivo, id_sector, duracion_min, id_dispositivo),
        _credenciales_perfil(),
    )
    return fila["id_solicitud"]


def crear_accion_restringida(id_usuario: int, id_dispositivo: int, consigna: int,
                             prioridad: str, motivo: str, duracion_min: int) -> int:
    """Pide poner un actuador en un valor de su banda restringida (RF-058)."""
    fila = _consultar_uno(
        "CALL crear_accion_restringida(%s, %s, %s, %s, %s, %s)",
        (id_usuario, id_dispositivo, consigna, prioridad, motivo, duracion_min),
        _credenciales_perfil(),
    )
    return fila["id_solicitud"]


def actuadores_restringibles(id_usuario: int) -> list[dict]:
    """Actuadores que puede manejar y tienen bandas, con ellas."""
    return _consultar_todos(
        "CALL actuadores_restringibles(%s)", (id_usuario,), _credenciales_perfil()
    )


def mis_solicitudes(id_usuario: int) -> list[dict]:
    """Solicitudes del usuario, la más nueva primero."""
    return _consultar_todos(
        "CALL mis_solicitudes(%s)", (id_usuario,), _credenciales_perfil()
    )


def cancelar_solicitud(id_usuario: int, id_solicitud: int) -> None:
    _ejecutar(
        "CALL cancelar_solicitud(%s, %s)", (id_usuario, id_solicitud), _credenciales_perfil()
    )


def sectores(id_usuario: int) -> list[dict]:
    return _consultar_todos("CALL sectores(%s)", (id_usuario,), _credenciales_perfil())


def dispositivos_sector(id_usuario: int, id_sector: int) -> list[dict]:
    return _consultar_todos(
        "CALL dispositivos_sector(%s, %s)", (id_usuario, id_sector), _credenciales_perfil()
    )


# Aprobaciones (RF-076), con el usuario de BD del perfil

def por_aprobar(id_usuario: int) -> list[dict]:
    """Solicitudes pendientes que el usuario puede aprobar o rechazar."""
    return _consultar_todos("CALL por_aprobar(%s)", (id_usuario,), _credenciales_perfil())


def _decidir(id_usuario: int, id_solicitud: int, decision: str, comentario: str) -> None:
    _ejecutar(
        "CALL decidir_solicitud(%s, %s, %s, %s)",
        (id_usuario, id_solicitud, decision, comentario),
        _credenciales_perfil(),
    )


def aprobar_solicitud(id_usuario: int, id_solicitud: int, comentario: str = "") -> None:
    _decidir(id_usuario, id_solicitud, "aceptada", comentario)


def rechazar_solicitud(id_usuario: int, id_solicitud: int, comentario: str = "") -> None:
    _decidir(id_usuario, id_solicitud, "rechazada", comentario)


# Permisos de un solo uso (RF-077), con el usuario de BD del perfil

def mis_permisos_activos(id_usuario: int) -> list[dict]:
    """Permisos que se pueden empezar o que están en marcha, el que vence antes primero."""
    return _consultar_todos(
        "CALL mis_permisos_activos(%s)", (id_usuario,), _credenciales_perfil()
    )


def iniciar_permiso(id_usuario: int, id_solicitud: int) -> None:
    """Usa el permiso: solo se puede una vez y antes de que caduque."""
    _ejecutar(
        "CALL iniciar_permiso(%s, %s)", (id_usuario, id_solicitud), _credenciales_perfil()
    )


def fijar_consigna(id_usuario: int, dispositivo: str, consigna: int) -> None:
    """Pone la consigna de un actuador; la BD comprueba si se puede."""
    _ejecutar(
        "CALL fijar_consigna(%s, %s, %s)", (id_usuario, dispositivo, consigna),
        _credenciales_perfil(),
    )


def cerrar_permiso(id_usuario: int, id_solicitud: int, justificacion: str) -> None:
    _ejecutar(
        "CALL cerrar_permiso(%s, %s, %s)",
        (id_usuario, id_solicitud, justificacion),
        _credenciales_perfil(),
    )


# Barrera y cámara (RF-063, 065, 069), con el usuario de BD del perfil

def accesos_autorizados(id_usuario: int) -> list[dict]:
    """Permisos de acceso_sector que aún pueden abrir la barrera."""
    return _consultar_todos(
        "CALL accesos_autorizados(%s)", (id_usuario,), _credenciales_perfil()
    )


def abrir_barrera(id_usuario: int, id_solicitud: int) -> None:
    """Abre la barrera con el permiso de quien pasa; cada permiso abre una vez."""
    _ejecutar(
        "CALL abrir_barrera(%s, %s)", (id_usuario, id_solicitud), _credenciales_perfil()
    )


def cerrar_barrera(id_usuario: int) -> None:
    _ejecutar("CALL cerrar_barrera(%s)", (id_usuario,), _credenciales_perfil())


def estado_camara(id_usuario: int) -> dict | None:
    return _consultar_uno("CALL estado_camara(%s)", (id_usuario,), _credenciales_perfil())


def mover_camara(id_usuario: int, giro: int, inclinacion: int, zoom: int) -> None:
    _ejecutar(
        "CALL mover_camara(%s, %s, %s, %s)", (id_usuario, giro, inclinacion, zoom),
        _credenciales_perfil(),
    )


# Alarmas de acceso (RF-071), con el usuario de BD del perfil

def alarmas_acceso(id_usuario: int) -> list[dict]:
    """Sin atender primero, por prioridad; y las atendidas en las últimas 24 h."""
    return _consultar_todos("CALL alarmas_acceso(%s)", (id_usuario,), _credenciales_perfil())


def atender_alarma_acceso(id_usuario: int, id_alarma: int) -> None:
    _ejecutar(
        "CALL atender_alarma_acceso(%s, %s)", (id_usuario, id_alarma), _credenciales_perfil()
    )


# Registro de auditoría (RF-089), con el usuario de BD del perfil

def consultar_registro(id_usuario: int, login: str | None = None, accion: str | None = None,
                       desde: datetime | None = None,
                       hasta: datetime | None = None) -> list[dict]:
    """Lo que el perfil puede ver del registro, lo más reciente primero (máximo 500)."""
    return _consultar_todos(
        "CALL a3i_auditoria.consultar_registro(%s, %s, %s, %s, %s)",
        (id_usuario, login, accion, desde, hasta),
        _credenciales_perfil(),
    )


# Simulador de lecturas (RF-029), con a3i_simulador

def _credenciales_simulador() -> Credenciales:
    return config.DB_USUARIO_SIMULADOR, config.DB_PASSWORD_SIMULADOR


def variables_simulador() -> list[dict]:
    """Variables con su rango normal, para inventar las lecturas."""
    return _consultar_todos(
        "SELECT id_variable, nombre, minimo_normal, maximo_normal FROM variable",
        (),
        _credenciales_simulador(),
    )


def insertar_lectura(id_variable: int, valor: float) -> None:
    """La fecha y hora la pone MariaDB."""
    _ejecutar(
        "INSERT INTO a3i_lecturas.lectura (id_variable, valor) VALUES (%s, %s)",
        (id_variable, valor),
        _credenciales_simulador(),
    )


def actualizar_actuadores() -> None:
    """Acerca cada actuador a su consigna lo que avanza en una vuelta del simulador."""
    _ejecutar("CALL actualizar_actuadores()", (), _credenciales_simulador())


# Cuentas: desbloqueo (RF-084), baja y reactivación (RF-083), con a3i_tech

def cuentas(id_usuario: int) -> list[dict]:
    """Todas las cuentas, con la última solicitud de desbloqueo, baja o reactivación
    que el usuario pidió para cada una."""
    return _consultar_todos("CALL cuentas(%s)", (id_usuario,), _credenciales_perfil())


def crear_desbloqueo(id_usuario: int, login: str, prioridad: str, motivo: str,
                     duracion_min: int) -> int:
    """Pide el desbloqueo de una cuenta bloqueada y devuelve el id de la solicitud."""
    fila = _consultar_uno(
        "CALL crear_desbloqueo(%s, %s, %s, %s, %s)",
        (id_usuario, login, prioridad, motivo, duracion_min),
        _credenciales_perfil(),
    )
    return fila["id_solicitud"]


def desbloquear_cuenta(id_usuario: int, login: str) -> None:
    """Desbloquea la cuenta y gasta el permiso en ejecución."""
    _ejecutar(
        "CALL desbloquear_cuenta(%s, %s)", (id_usuario, login), _credenciales_perfil()
    )


def crear_baja(id_usuario: int, login: str, prioridad: str, motivo: str,
               duracion_min: int) -> int:
    """Pide la baja de una cuenta activa o bloqueada y devuelve el id de la solicitud."""
    fila = _consultar_uno(
        "CALL crear_baja(%s, %s, %s, %s, %s)",
        (id_usuario, login, prioridad, motivo, duracion_min),
        _credenciales_perfil(),
    )
    return fila["id_solicitud"]


def crear_reactivacion(id_usuario: int, login: str, prioridad: str, motivo: str,
                       duracion_min: int) -> int:
    """Pide la reactivación de una cuenta desactivada y devuelve el id de la solicitud."""
    fila = _consultar_uno(
        "CALL crear_reactivacion(%s, %s, %s, %s, %s)",
        (id_usuario, login, prioridad, motivo, duracion_min),
        _credenciales_perfil(),
    )
    return fila["id_solicitud"]


def desactivar_cuenta(id_usuario: int, login: str) -> None:
    """Desactiva la cuenta y gasta el permiso en ejecución."""
    _ejecutar(
        "CALL desactivar_cuenta(%s, %s)", (id_usuario, login), _credenciales_perfil()
    )


def reactivar_cuenta(id_usuario: int, login: str) -> None:
    """Reactiva la cuenta y gasta el permiso en ejecución."""
    _ejecutar(
        "CALL reactivar_cuenta(%s, %s)", (id_usuario, login), _credenciales_perfil()
    )


# Cambio de nivel (RF-026), con a3i_tech

def crear_cambio_nivel(id_usuario: int, login: str, nivel: int, prioridad: str, motivo: str,
                       duracion_min: int) -> int:
    """Pide el cambio de nivel de una cuenta activa y devuelve el id de la solicitud."""
    fila = _consultar_uno(
        "CALL crear_cambio_nivel(%s, %s, %s, %s, %s, %s)",
        (id_usuario, login, nivel, prioridad, motivo, duracion_min),
        _credenciales_perfil(),
    )
    return fila["id_solicitud"]


def cambiar_nivel(id_usuario: int, login: str) -> None:
    """Pone el nivel aprobado y gasta el permiso en ejecución."""
    _ejecutar("CALL cambiar_nivel(%s, %s)", (id_usuario, login), _credenciales_perfil())
