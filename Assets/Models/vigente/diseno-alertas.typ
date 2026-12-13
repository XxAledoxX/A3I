// Diseño de alertas y alarmas (RF-038)
// Generar: typst compile diseno-alertas.typ Diseno-alertas.pdf
#import "plantilla-modelos.typ": *

#show: documento.with(cabecera: "Proyecto de Ingeniería I · RF-038", titulo: "Diseño de alertas y alarmas")

Cómo se detectan, se guardan, se muestran y se gestionan los valores fuera de rango. Quién ve y quién actúa sigue `Reglas-acceso.pdf`; los valores de cada dato están en `Diccionario-dominios.pdf`. La tabla está en `Diagrama-ER.png` y `Modelo-relacional.png`.

== 1. Conceptos

#tabla(
  columnas: (0.8fr, 3fr),
  cabeceras: ("Concepto", "Qué es"),
  mono-primera: false,
  ([*Alerta*], [El registro en la base de datos.]),
  ([*Aviso*], [La variable está a menos del 10 % del ancho del rango de uno de sus límites.]),
  ([*Alarma*], [La variable ha pasado su límite.]),
)

- Límites: `minimo_normal` y `maximo_normal` de `variable`. El ancho del rango es la diferencia entre los dos. El 10 % es `porcentaje_aviso` en la tabla `parametro`.
- La llama no tiene rango: valor 1 → alarma directa.
- Por ahora las alertas solo informan: no hay acciones automáticas.

#tabla(
  columnas: (1.6fr, 1fr, 1.6fr),
  cabeceras: ("Variable", "Rango", "Aviso por abajo / por arriba"),
  mono-primera: false,
  ("Temperatura interior", "40–70", "43 / 67"),
  ("Humedad interior", "30–50", "32 / 48"),
  ("Temperatura ambiente", "18–26", "18,8 / 25,2"),
  ("Humedad ambiente", "40–60", "42 / 58"),
  ("Calidad del aire", "400–900", "450 / 850"),
  ("Caudal", "8–15", "8,7 / 14,3"),
)

== 2. Estados

#tabla(
  columnas: (1fr, 2.2fr, 1.2fr),
  cabeceras: ("Estado", "Quién lo pone", "Columna"),
  ("pendiente", "El trigger.", "To do"),
  ("en_curso", "El jefe, al asignarla.", "Doing"),
  ("por_revisar", "El empleado asignado, al terminar.", "Doing, con marca"),
  ("resuelta", "El jefe, solo si la última lectura es normal.", "Done"),
)

Solo se avanza hacia delante, salvo Devolver, que vuelve de `por_revisar` a `en_curso` con un motivo.

== 3. Detección

+ *Trigger después de cada lectura* en `a3i_lecturas.lectura`. El de RF-030 actúa antes y descarta lo imposible: solo las lecturas válidas generan alertas.
+ *Una alerta activa por variable.* Mientras esté activa, las lecturas malas siguientes no crean otra.
+ *Aviso que pasa a alarma.* La misma alerta sube de nivel y se guarda la lectura que la hizo subir. Si el valor vuelve a zona de aviso, sigue siendo alarma hasta que se resuelve.
+ *Mantenimiento.* Los dispositivos en mantenimiento no se comparan, salvo la llama, que se compara siempre.
+ *Histórico.* El script `011` (después del `006` y del `010`) crea la tabla y genera las alertas del histórico con la misma regla: varias lecturas malas seguidas son una alerta. Todas quedan `resuelta`, con fechas del histórico. Las resuelve `jefesector_cien` en el sector científico, `jefe_cien` en el crítico y `jefe_seg` en la llama. Al final crea el trigger. Después del reset solo inserta el simulador, así que el trigger solo actúa sobre sus datos.

#nota[Descartado: que el simulador cree el trigger al arrancar. Haría falta dar a `a3i_simulador` permiso para crear triggers, y ahora solo inserta lecturas. Va contra el mínimo privilegio.]

== 4. Quién ve y quién gestiona

*Ver.* Misma regla que el contenido: si ves la variable, ves sus alertas.

#tabla(
  columnas: (1fr, 3fr),
  cabeceras: ("Perfil", "Ve las alertas de…"),
  mono-primera: false,
  ("Científicos", "Las variables de su sector. Los jefes y subjefes de perfil, las de todos sus sectores hasta su nivel. También la llama."),
  ("Seguridad", "Solo la llama. El sector general no tiene variables."),
  ("Tech", "Ninguna lista de alertas. Le basta el estado de los equipos y la llama en su panel."),
  ("Con una solicitud vigente en otro sector", "También las de ese sector, mientras dure."),
)

*Gestionar* (asignar, devolver y resolver):
- Los jefes y subjefes del sector y los jefes y subjefes de perfil que ven ese sector.
- Las alertas de la llama, solo el jefe y el subjefe de perfil de Seguridad.
- El empleado asignado la da por terminada. Si hay que tocar un equipo, abre una solicitud ligada a la alerta.
- A Tech no se le asignan alertas: entra siempre por solicitud.

== 5. Pantalla

*«Avisos y alarmas».* Ya está en el menú de Científicos. Se añade en Seguridad. En Tech no.

+ Tres secciones: To do (`pendiente`), Doing (`en_curso`, y `por_revisar` con marca) y Done (`resuelta`).
+ En cada sección, primero las alarmas y luego los avisos.
+ Colores de `app/view/estilos/a3i.qss`: aviso → `estado="aviso"` (ámbar); alarma → `estado="alarma"` (rojo); Done → `estado="neutro"` (gris).
+ Done enseña solo las de las últimas 24 h, con un filtro para ver más. To do y Doing, todas las activas.
+ Refresco cada 5 s con el mismo hilo que el panel (RF-017).
+ Al pulsar una tarjeta se ve el detalle: variable, valor, fecha, tipo, asignado y solicitudes ligadas.

*Botones.* En el Sprint 3 se ven pero están desactivados, con «Disponible en el Sprint 4» al pasar el ratón.

#{
  set text(size: 8.5pt)
  tabla(
    columnas: (1.1fr, 0.9fr, 1.2fr, 1.2fr, 1.8fr),
    cabeceras: ("Estado", "Botón", "Quién", "Qué hace", "Condición"),
    ("pendiente", "Asignar", "Jefe con autoridad sobre el sector", [Elige empleado → `en_curso`], "Empleado del sector y del perfil responsable."),
    ("en_curso", "Terminada", "Solo el asignado", [→ `por_revisar`], "—"),
    ("por_revisar", "Resolver", "Jefe", [→ `resuelta`], [Última lectura normal. Si no, botón apagado con «La variable sigue fuera de rango».]),
    ("por_revisar", "Devolver", "Jefe", [→ `en_curso` (mismo empleado)], "Motivo obligatorio."),
    ([`pendiente` o `en_curso`], "Crear solicitud", "Solo el asignado", "Formulario de solicitud ligado a la alerta.", "—"),
  )
}

Cada botón llama a un procedimiento que comprueba quién lo pulsa (RF-013). La pantalla solo oculta.

== 6. Tabla `alerta`

#origen("a3i.alerta", false)
#tabla(
  columnas: (1.5fr, 3fr),
  cabeceras: ("Columna", "Para qué"),
  ("id_alerta", "Clave primaria."),
  ("id_variable", [FK a `variable`. Clave de «una alerta activa por variable».]),
  ("tipo", [`aviso` o `alarma`.]),
  ("estado", [`pendiente`, `en_curso`, `por_revisar` o `resuelta`.]),
  ("id_lectura", [*Sin FK.* Lectura que la creó; de ella salen el valor y la fecha.]),
  ("id_lectura_alarma", [*Sin FK*, NULL. Lectura que la hizo subir a alarma.]),
  ("id_encargado", [FK a `usuario`, NULL. Empleado que la atiende.]),
  ("id_asignador", [FK a `usuario`, NULL. Jefe que se la asigna.]),
  ("fecha_asignacion", "Cuándo se asigna."),
  ("fecha_terminada", [Cuándo el empleado la pasa a `por_revisar`.]),
  ("motivo_devolucion", "NULL. Por qué el jefe la devuelve. Se sobrescribe."),
  ("id_revisor", [FK a `usuario`, NULL. Jefe que la resuelve.]),
  ("fecha_resolucion", "Cuándo se resuelve."),
)

#tabla(
  columnas: (1.5fr, 3fr),
  cabeceras: ("Decisión", "Motivo"),
  mono-primera: false,
  ([Aviso al 10 % del ancho del rango], [Con el 10 % del límite, la temperatura ambiente estaba en aviso el 43,8 % del tiempo y la humedad ambiente el 34,3 %. Con el ancho, el 0,2 % y el 0 %. La banda queda igual por arriba y por abajo.]),
  ([Descartado: 10 % del límite], [Deja las variables de rango estrecho casi siempre en aviso.]),
  ([`alerta` en `a3i`],[La FK desde `solicitud` a la alerta necesita que esté en la misma BD.]),
  ([`id_lectura` sin FK], [Una FK de `a3i.alerta` a `a3i_lecturas.lectura` crea un círculo con la FK de `lectura` a `a3i.variable`: ninguna BD se puede borrar primero y el reset falla. Riesgo mínimo: las lecturas no se borran nunca y solo el trigger escribe `id_lectura`.]),
  ([`id_variable` con FK], [La regla «una activa por variable» se comprueba sin salir de `a3i` y con integridad.]),
  ([`motivo_devolucion` como columna], [Cada motivo es de una sola alerta. Una tabla de motivos no guardaría la historia; la guarda la auditoría del Sprint 4 (OE-11).]),
  ([Descartado: apagar las FK en el reset], [Hay que tocar `reset_db.sh` y las dos BD quedan atadas en los dos sentidos.]),
  ([Descartado: copiar variable, valor y fecha], [Datos repetidos. Mismo criterio que en RF-027: `lectura` sin `id_sensor`.]),
)
