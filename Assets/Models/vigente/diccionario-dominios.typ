// Diccionario de dominios (RF-001, ampliado en RF-025)
// Generar: typst compile diccionario-dominios.typ Diccionario-dominios.pdf
#import "plantilla-modelos.typ": *

#show: documento.with(cabecera: "Proyecto de Ingeniería I · RF-001 · RF-006 · RF-025 · RF-038 · RF-046 · RF-058 · RF-074 · RF-075 · RF-076 · RF-077 · RF-078 · RF-087", titulo: "Diccionario de dominios")

Valores permitidos para los datos del usuario, del sector, de los dispositivos, de las alertas, de las solicitudes, de las notificaciones y del registro de auditoría. El *valor interno* es el que se guarda en la base de datos y se usa en el código; la *etiqueta* es lo que se muestra en pantalla. La traducción la hacen las vistas de `app/view/`: `VentanaPrincipal` (`ETIQUETAS_PERFIL` y `ETIQUETAS_RANGO`) y cada vista con las suyas, como `vista_solicitudes.py` (`ETIQUETAS_TIPO`, `ETIQUETAS_ESTADO` y `ETIQUETAS_FASE`).

== 1. Perfil
#origen("usuario.perfil, sector.perfil (ENUM)", "perfil: str")
#tabla(
  ("cientificos", "Científicos", "Personal científico del laboratorio."),
  ("seguridad", "Seguridad", "Personal de seguridad."),
  ("tech", "Tech/Mantenimiento", "Personal técnico y de mantenimiento."),
)
#nota[Obligatorio. Cada usuario tiene exactamente un perfil. No hay tabla `perfil`: es un `ENUM('cientificos', 'seguridad', 'tech')`. En `sector`, el perfil indica de quién es el contenido de ese sector.]

== 2. Nivel de seguridad
#origen("usuario.nivel (TINYINT)", "nivel: int")
#tabla(
  ("1", "Nivel 1", "Nivel mínimo. Valor por defecto."),
  ("2", "Nivel 2", ""),
  ("3", "Nivel 3", ""),
  ("4", "Nivel 4", "Nivel máximo."),
)
#nota[Obligatorio. `CHECK (nivel BETWEEN 1 AND 4)`, `DEFAULT 1`.]

== 3. Rango
#origen("usuario.rango (ENUM)", "rango: str")
#tabla(
  ("empleado", "Empleado", "Sin responsabilidad de mando."),
  ("jefe_sector", "Jefe de sector", "Responsable de un sector."),
  ("subjefe_sector", "Subjefe de sector", "Segundo responsable de un sector."),
  ("jefe_perfil", "Jefe de perfil", "Responsable de todo un perfil."),
  ("subjefe_perfil", "Subjefe de perfil", "Segundo responsable de un perfil."),
)
#nota[Obligatorio y sin valor por defecto: el rango se asigna siempre de forma explícita.]

== 4. Estado de la cuenta
#origen("usuario.estado (ENUM)", none)
#tabla(
  ("activo", "—", "Puede iniciar sesión. Valor por defecto."),
  ("bloqueado", "—", [Bloqueada al llegar a `MAX_INTENTOS_FALLIDOS` = 5. En el Sprint 1 se desbloquea a mano en la BD.]),
  ("desactivado", "—", "Dada de baja. No puede iniciar sesión."),
)
#nota[Obligatorio, `DEFAULT 'activo'`. No se muestra: solo existe un `Usuario` si la cuenta está en estado `activo`.]

== 5. Contador de intentos fallidos
#origen("usuario.intentos_fallidos (TINYINT UNSIGNED)", none)
`NOT NULL`, `DEFAULT 0`. Suma 1 con cada contraseña incorrecta, vuelve a 0 tras un login correcto y, al llegar a 5, la cuenta pasa a `bloqueado`. No se muestra en pantalla.

== 6. Sector
#origen("sector.nombre (VARCHAR(20)), sector.nivel (TINYINT), sector.perfil (ENUM)", false)
#tabla(
  columnas: (1fr, 0.6fr, 1fr, 1.9fr),
  cabeceras: ("Nombre", "Nivel", "Perfil", "Dispositivos"),
  ("general", "1", "seguridad", "Barrera y cámara."),
  ("cientifico", "2", "cientificos", "Temperatura y humedad ambiente, calidad del aire, caudal, bomba y humidificador."),
  ("critico", "3", "cientificos", "Temperatura y humedad interior, llama y turbina."),
)
#nota[`nombre` obligatorio y único. `nivel` obligatorio, `CHECK (nivel BETWEEN 1 AND 4)`; el nivel de un dispositivo es el de su sector. `perfil` es el perfil responsable del contenido del sector.]

== 7. Sector del usuario
#origen("usuario.id_sector (INT, FK → sector)", none)
Obligatorio: todo usuario pertenece a un sector. Indica sobre qué dispositivos trabaja. Aún no forma parte de `Usuario`.

== 8. Estado del equipo
#origen("dispositivo.estado (ENUM)", false)
#tabla(
  ("operativo", "Operativo", "Funciona con normalidad. Valor por defecto."),
  ("a_revisar", "A revisar", "Tiene que revisarlo Tech."),
  ("mantenimiento", "En mantenimiento", "Tech está trabajando en él."),
  ("sin_conexion", "Sin conexión", "No responde."),
)
#nota[Obligatorio, `DEFAULT 'operativo'`. Lo gestiona el perfil Tech.]

== 9. Visible para todos
#origen("dispositivo.visible_todos (BOOLEAN)", false)
`NOT NULL`, `DEFAULT FALSE`. Solo es `TRUE` en la llama: la ven todos los usuarios sin mirar perfil, sector ni nivel.

== 10. Movimiento del actuador
#origen("actuador.movimiento (ENUM)", false)
#tabla(
  ("inmovil", "Inmóvil", "Ha llegado a la consigna. Valor por defecto."),
  ("en_movimiento", "En movimiento", "Se está moviendo hacia la consigna."),
)
#nota[Obligatorio, `DEFAULT 'inmovil'`. Mientras está `en_movimiento` no acepta otra consigna.]

== 11. Consigna, posición, velocidad y bandas del actuador
#origen("actuador.consigna, actuador.posicion (TINYINT UNSIGNED)", false)
Porcentaje de 0 a 100 (`CHECK (consigna <= 100 AND posicion <= 100)`), `DEFAULT 0`. La consigna es el valor pedido y la posición, el valor actual. Qué es la posición en cada actuador:
#tabla(
  columnas: (1fr, 2.6fr),
  cabeceras: ("Actuador", "Posición y movimiento"),
  ("turbina", [Potencia en %. `en_movimiento` mientras sube o baja hacia la consigna.]),
  ("bomba_agua", [Caudal en % del máximo. `en_movimiento` mientras cambia el caudal.]),
  ("humidificador", [Potencia en %. `en_movimiento` mientras cambia la potencia.]),
  ("barrera", [Solo 0 (cerrada) o 100 (abierta). `en_movimiento` mientras abre o cierra.]),
  ("camara", [No usa la posición. Siempre `inmovil`.]),
)

// Sin partir: la línea BD va con su lista
#block(breakable: false)[
#origen("actuador.velocidad, actuador.max_normal, actuador.max_restringida (TINYINT UNSIGNED)", false)
- `velocidad`: puntos de posición por segundo. De 1 a 100 (`ck_actuador_velocidad`), `DEFAULT 25`.
- `max_normal` y `max_restringida`: bandas de la consigna. Hasta `max_normal`, normal; hasta `max_restringida`, restringida; por encima, prohibida. Las dos NULL si el actuador no tiene bandas (barrera y cámara). Si tiene, `max_normal <= max_restringida <= 100` (`ck_actuador_bandas`).
]

#tabla(
  columnas: (1fr, 0.8fr, 0.8fr, 0.8fr),
  cabeceras: ("Actuador", "max_normal", "max_restringida", "velocidad"),
  ("turbina", "70", "90", "2"),
  ("bomba_agua", "80", "95", "5"),
  ("humidificador", "60", "85", "10"),
  ("barrera", "NULL", "NULL", "25"),
  ("camara", "NULL", "NULL", "25"),
)
#nota[Los valores se cargan en `db/017`. Diseño en `Diseno-actuadores.pdf`.]

#origen("actuador.fecha_consigna (DATETIME), actuador.id_usuario_consigna (INT, FK)", false)
Cuándo se fijó la última consigna y quién la fijó. NULL hasta la primera orden. `id_usuario_consigna` apunta a `usuario` (`fk_actuador_usuario`).

== 12. Intervalo de lectura del sensor
#origen("sensor.intervalo_segundos (SMALLINT UNSIGNED)", false)
Segundos entre dos lecturas del sensor. `NOT NULL`, `DEFAULT 5`.

== 13. Tipo de alerta
#origen("alerta.tipo (ENUM)", false)
#tabla(
  ("aviso", "Aviso", "La variable está a menos del 10 % del ancho del rango de uno de sus límites."),
  ("alarma", "Alarma", "La variable ha pasado su límite. La llama con valor 1 es alarma directa."),
)
#nota[El 10 % es el parámetro `porcentaje_aviso` (sección 24). Un aviso puede subir a alarma en la misma alerta. No vuelve a aviso.]

== 14. Estado de la alerta
#origen("alerta.estado (ENUM)", false)
#tabla(
  ("pendiente", "Pendiente", "Sale en To do. La crea el trigger."),
  ("en_curso", "En curso", "Sale en Doing. El jefe la ha asignado a un empleado."),
  ("por_revisar", "Por revisar", "Sale en Doing, con marca. El empleado asignado la da por terminada."),
  ("resuelta", "Resuelta", "Sale en Done. El jefe la cierra. Solo si la última lectura es normal."),
)
#nota[Solo se avanza hacia delante, salvo Devolver, que vuelve a `en_curso` con un motivo.]

== 15. Motivo de devolución
#origen("alerta.motivo_devolucion (VARCHAR(255))", false)
NULL. Por qué el jefe devuelve la alerta a `en_curso`. Obligatorio al devolver. Se sobrescribe en cada devolución.

== 16. Lecturas de la alerta
#origen("alerta.id_lectura, alerta.id_lectura_alarma (BIGINT, sin FK)", false)
`id_lectura` es la lectura que creó la alerta; de ella salen el valor y la fecha. `id_lectura_alarma` es la lectura que la hizo subir a alarma; NULL si no ha subido.

Las dos apuntan a `a3i_lecturas.lectura` *sin FK*. Una FK de `a3i.alerta` a `a3i_lecturas.lectura` crearía un círculo con la FK de `lectura` a `a3i.variable`: ninguna BD se podría borrar primero y el reset fallaría. Riesgo mínimo: las lecturas no se borran nunca y solo el trigger escribe estas columnas.

== 17. Tipo de solicitud
#origen("solicitud.tipo (ENUM)", false)
#tabla(
  ("cambio_equipo", "Cambio en un equipo", "Cambiar o sustituir un dispositivo. Solo Tech."),
  ("mantenimiento", "Mantenimiento", "Poner un dispositivo en mantenimiento. Solo Tech."),
  ("revision", "Revisión", "Revisar un dispositivo. Todos los perfiles."),
  ("accion_restringida", "Acción restringida", "Poner un actuador en un valor de su banda restringida (RF-058). Solo Científicos."),
  ("alta_usuario", "Alta de usuario", "Sprint 4."),
  ("baja_usuario", "Baja de usuario", "Sprint 4."),
  ("modificacion_usuario", "Modificación de usuario", "Sprint 4."),
  ("cambio_nivel", "Cambio de nivel", "Sprint 4."),
  ("acceso_sector", "Acceso a un sector", "Entrar en otro sector. Todos los perfiles. No lleva dispositivo."),
)
#nota[Obligatorio. Tech pide `cambio_equipo`, `mantenimiento`, `revision` y `acceso_sector`; Científicos y Seguridad, `revision` y `acceso_sector`. Lo comprueba `crear_solicitud` (`db/013`). Científicos también pide `accion_restringida` con `crear_accion_restringida` (`db/019`), para un actuador con bandas que pueda manejar (`puede_manejar`, `db/018`). `acceso_sector` no vale para el sector propio.]

== 18. Prioridad
#origen("solicitud.prioridad (ENUM)", false)
#tabla(
  ("baja", "Baja", ""),
  ("normal", "Normal", "Valor por defecto."),
  ("alta", "Alta", ""),
)
#nota[Obligatorio, `DEFAULT 'normal'`. «Por aprobar» enseña primero las de prioridad alta.]

== 19. Estado de la solicitud
#origen("solicitud.estado (ENUM)", false)
#tabla(
  ("pendiente", "Pendiente", "Espera la decisión de un jefe o subjefe. Valor por defecto."),
  ("aceptada", "Aceptada", "Un jefe o subjefe la ha aprobado. Es un permiso de un solo uso."),
  ("rechazada", "Rechazada", "Un jefe o subjefe la ha rechazado."),
  ("cancelada", "Cancelada", "El solicitante la ha cancelado cuando estaba pendiente."),
  ("caducada", "Caducada", [Aceptada, pero no se empezó en `plazo_inicio_min` minutos.]),
)
#nota[Obligatorio, `DEFAULT 'pendiente'`. Basta una decisión (`db/014`). Las aceptadas se muestran con su fase (sección 20). Una autorizada con el plazo vencido se muestra como caducada (`db/016`), aunque todavía no se haya cambiado en la tabla.]

== 20. Fase del permiso
#origen("solicitud.fase (ENUM)", false)
#tabla(
  ("autorizada", "Autorizada", [Aprobada y sin empezar. Se puede iniciar hasta `fecha_caducidad`.]),
  ("ejecucion", "En ejecución", [Iniciada. Dura `duracion_min` minutos desde `fecha_inicio`.]),
  ("cierre", "Cerrada", "Cerrada por quien la inició, con justificación."),
)
#nota[NULL salvo en las aceptadas: `CHECK ((estado = 'aceptada') = (fase IS NOT NULL))` (`ck_solicitud_fase`). Solo avanza hacia delante. Un permiso se inicia una sola vez (`db/015`).]

== 21. Objetivo de la solicitud
#origen("objetivo_solicitud.id_dispositivo, objetivo_solicitud.id_usuario (INT, FK)", false)
Como mucho un objetivo por solicitud (`uq_objetivo_solicitud`). Es un dispositivo o un usuario, nunca los dos (`ck_objetivo_uno`). En el Sprint 3 solo hay dispositivos: lo llevan todos los tipos menos `acceso_sector`, y tiene que ser del sector de la solicitud. `fecha_uso` se rellena al iniciar el permiso.

#origen("objetivo_solicitud.consigna (TINYINT UNSIGNED), objetivo_solicitud.fecha_orden (DATETIME)", false)
- `consigna`: NULL salvo en la acción restringida (RF-058). Es el valor autorizado para el actuador, de 0 a 100, y solo con un dispositivo (`ck_objetivo_consigna`). `crear_accion_restringida` solo la acepta dentro de la banda restringida.
- `fecha_orden`: NULL mientras el permiso no se ha usado. Cuándo `fijar_consigna` dio la orden con él; solo hay una. Solo con consigna (`ck_objetivo_orden`).

== 22. Duración, motivo y justificación de cierre
#origen("solicitud.duracion_min (SMALLINT UNSIGNED), solicitud.motivo (VARCHAR(255)), solicitud.justificacion_cierre (TEXT)", false)
- `duracion_min`: obligatoria. Minutos que dura el permiso una vez iniciado. De 1 a `duracion_max_min` (480). `CHECK (duracion_min > 0)`; el máximo lo comprueba `crear_solicitud`.
- `motivo`: obligatorio y no vacío. Se guarda sin espacios al principio ni al final.
- `justificacion_cierre`: NULL hasta el cierre. Obligatoria y no vacía al cerrar el permiso.

== 23. Aprobación
#origen("aprobacion.decision (ENUM), aprobacion.comentario (VARCHAR(255))", false)
#tabla(
  ("aceptada", "—", "El jefe o subjefe aprueba la solicitud."),
  ("rechazada", "—", "El jefe o subjefe la rechaza."),
)
#nota[`decision` obligatoria. `comentario` opcional: si llega vacío, se guarda NULL. Cada usuario decide una vez sobre cada solicitud (PK `(id_solicitud, id_usuario)`) y nunca sobre la suya.]

== 24. Parámetros
#origen("parametro.nombre (VARCHAR(40)), parametro.valor (INT)", false)
#tabla(
  columnas: (1.2fr, 0.5fr, 2.3fr),
  cabeceras: ("Nombre", "Valor", "Para qué"),
  ("duracion_max_min", "480", [Duración máxima de un permiso, en minutos. Lo usa `db/013`.]),
  ("plazo_inicio_min", "60", [Minutos para iniciar un permiso aprobado. Lo usan `db/014` y `db/015`.]),
  ("porcentaje_aviso", "10", [Margen del aviso, en % del ancho del rango. Lo usa `db/011`.]),
  ("espera_consigna_s", "20", [Segundos mínimos entre dos órdenes al mismo actuador (RF-057).]),
  ("paso_simulador_s", "5", [Segundos entre dos pasos del simulador al mover los actuadores.]),
)
#nota[Se crean en `db/010`; `espera_consigna_s` y `paso_simulador_s`, en `db/017`. Si falta uno, el procedimiento que lo usa da error.]

== 25. Notificación (RF-006)
#origen("notificacion.tipo (ENUM), notificacion.leida (BOOLEAN)", false)
#tabla(
  ("bloqueo_cuenta", "—", [Se ha bloqueado una cuenta. La crea un trigger (`db/012`).]),
)
#nota[`tipo` obligatorio. `leida`: `NOT NULL`, `DEFAULT FALSE`; pasa a `TRUE` cuando el destinatario la marca como leída.]

== 26. Registro de auditoría (RF-087)
#origen("a3i_auditoria.registro (BD aparte)", false)
Las filas no se pueden cambiar ni borrar: los triggers `registro_sin_cambios` y `registro_sin_borrados` rechazan cualquier UPDATE o DELETE, también de root. Ningún usuario de BD de la app tiene permisos en esta BD.
#tabla(
  columnas: (1fr, 1.2fr, 2.2fr),
  cabeceras: ("Columna", "Tipo", "Descripción"),
  ("id_registro", "BIGINT UNSIGNED", [PK, `AUTO_INCREMENT`.]),
  ("fecha", "DATETIME(3)", [`NOT NULL`, `DEFAULT CURRENT_TIMESTAMP(3)`: con milisegundos.]),
  ("id_usuario", "INT", [NULL. Quién hizo la acción. *Sin FK* a `a3i.usuario`, para poder apuntar intentos de cuentas que no existen.]),
  ("login", "VARCHAR(30)", [NULL. Copia del login, para que la fila se entienda aunque la cuenta cambie.]),
  ("perfil", "ENUM", [NULL. Copia del perfil: `cientificos`, `seguridad` o `tech` (sección 1).]),
  ("accion", "VARCHAR(40)", [Obligatoria y no vacía (`ck_registro_accion`). La primera fila, de `db/024`, es `crear_registro`.]),
  ("objeto", "VARCHAR(30)", [NULL. Sobre qué se hizo la acción.]),
  ("id_objeto", "INT", [NULL. Id de ese objeto; si lo hay, `objeto` es obligatorio (`ck_registro_objeto`).]),
  ("detalle", "VARCHAR(500)", [NULL. Texto libre.]),
)
#nota[Índices `ix_registro_fecha (fecha)` e `ix_registro_usuario (id_usuario, fecha)`. Los triggers no paran un DROP o un TRUNCATE de root. Se crea en `db/024`.]
