#set document(title: "Modelo de niveles y solicitudes", author: "A3I")
#set page(paper: "a4", margin: (x: 2.2cm, y: 2cm), numbering: "1/1", number-align: right)
#set text(font: ("IBM Plex Sans", "DejaVu Sans"), size: 10pt, lang: "es")
#set par(justify: false, leading: 0.65em)
#show heading.where(level: 1): set text(size: 13pt, fill: rgb("#E2001A"))
#show heading.where(level: 1): it => block(above: 1.4em, below: 0.7em, it)
#show raw: set text(font: ("IBM Plex Mono", "DejaVu Sans Mono"), size: 9.5pt)
#set table(stroke: 0.5pt + rgb("#DDD6C7"), inset: 6pt)

#let estado(texto, color: rgb("#F4F1EA")) = box(
  fill: color, stroke: 0.5pt + rgb("#B8B0A0"), inset: (x: 7pt, y: 5pt), radius: 3pt,
  raw(texto),
)
#let flecha(texto) = box(inset: (x: 4pt))[#text(size: 8.5pt, fill: rgb("#666"))[#texto] →]

#text(size: 8.5pt, fill: rgb("#666"))[PROYECTO DE INGENIERÍA I · RF-074 · RF-076 · RF-077 · RF-080]

#text(size: 18pt, weight: "bold")[Modelo de niveles y solicitudes]

Cómo decide la aplicación quién puede pedir, aprobar y usar un permiso. Describe lo que hay en la base de datos al cerrar el Sprint 3 (scripts `010`, `013`, `014`, `015` y `016`). Qué ve cada usuario está en `Reglas-acceso.pdf`, y los valores de cada campo, en `Diccionario-dominios.pdf`.

= 1. Niveles, sectores y rangos

Cada usuario tiene un perfil (Científicos, Seguridad o Tech), un sector, un nivel del 1 al 4 y un rango.

#table(
  columns: (auto, auto, 1fr),
  table.header([*Sector*], [*Nivel*], [*Perfil responsable*]),
  [`general`], [1], [Seguridad],
  [`cientifico`], [2], [Científicos],
  [`critico`], [3], [Científicos],
)

- El *nivel* decide si un usuario puede actuar: necesita un nivel mayor o igual que el del sector.
- El *rango* da autoridad para aprobar: jefe o subjefe de sector y jefe o subjefe de perfil. Un empleado no aprueba nada.
- Nivel y autoridad son cosas distintas. Tener nivel 4 no deja aprobar sin el rango.

Lo que el nivel no permite se pide con una *solicitud*. Si se aprueba, da un *permiso* temporal de un solo uso.

= 2. Quién pide qué

#table(
  columns: (auto, auto, 1fr),
  table.header([*Tipo*], [*Quién lo pide*], [*Objetivo*]),
  [`acceso_sector`], [Todos], [Un sector que no sea el suyo, sin dispositivo],
  [`revision`], [Todos], [Un dispositivo del sector pedido],
  [`mantenimiento`], [Solo Tech], [Un dispositivo del sector pedido],
  [`cambio_equipo`], [Solo Tech], [Un dispositivo del sector pedido],
)

Cada solicitud lleva un motivo, una prioridad (baja, normal o alta) y una duración de 1 a 480 minutos. Tiene un solo objetivo.

La base de datos rechaza la solicitud si el tipo no le toca al perfil, si pide acceso a su propio sector, si falta el dispositivo o si el dispositivo es de otro sector. El usuario ve el mensaje de la regla que falla.

= 3. Quién aprueba

Con una aprobación basta y nadie aprueba su propia solicitud. Lo comprueba la función `puede_aprobar` (014) con la *regla N+1*: para un sector de nivel N hace falta un jefe o subjefe con nivel N+1, según la tabla. Se aplica igual a los cuatro tipos, según el sector pedido o el del dispositivo.

#table(
  columns: (auto, 1fr),
  table.header([*Sector*], [*Aprueba*]),
  [`general` (1)], [Jefe o subjefe de sector de Seguridad con nivel 2],
  [`cientifico` (2)], [Jefe o subjefe de sector de Científicos con nivel 3],
  [`critico` (3)], [Jefe o subjefe de perfil de Seguridad con nivel 4],
)

Por ejemplo, el mantenimiento de la turbina lo aprueba el jefe o subjefe de Seguridad, no el jefe de Tech. Así se entera el responsable del sector y se respeta el nivel 4. Cada jefe solo ve en «Por aprobar» lo que puede decidir.

= 4. Ciclo de una solicitud

#block(inset: (y: 4pt))[
  #estado("pendiente") #flecha[aprobada] #estado("autorizada", color: rgb("#E8F1E4"))
  #flecha[iniciada] #estado("ejecucion", color: rgb("#E8F1E4"))
  #flecha[cerrada] #estado("cierre", color: rgb("#E8F1E4"))
]

Desde `pendiente` también puede acabar en `cancelada` (la cancela quien la pidió) o `rechazada`. Desde `autorizada`, en `caducada` si no se empieza a tiempo. Una solicitud aprobada queda en estado `aceptada` y su permiso pasa por tres fases:

+ *Autorizada.* Hay que empezarla en 60 minutos. Si no, caduca.
+ *Ejecución.* Solo la inicia quien la pidió y solo una vez. Desde entonces dura los minutos pedidos.
+ *Cierre.* Quien la ejecutó la cierra con una justificación obligatoria. No se puede volver a usar.

Si se acaba el tiempo en ejecución, el permiso no se cierra solo, porque el cierre necesita la justificación. Sigue en «Mis permisos activos» como «Tiempo agotado» hasta que se cierra.

No hay tarea programada. La caducidad se aplica cuando se llama a un procedimiento de permisos, y «Mis solicitudes» ya enseña como caducado lo que ha pasado de plazo.

= 5. Parámetros

Están en la tabla `parametro` (010), para cambiarlos sin tocar código.

#table(
  columns: (auto, auto, 1fr),
  table.header([*Parámetro*], [*Valor*], [*Uso*]),
  [`duracion_max_min`], [480], [Duración máxima que se puede pedir],
  [`plazo_inicio_min`], [60], [Minutos para empezar un permiso aprobado],
)

= 6. Pendiente

- *Trabajos de Tech.* En el Sprint 4 pasarán a un flujo propio, con un jefe de Tech que asigna. Hasta entonces siguen la regla N+1.
- *`accion_restringida`.* Existe en la tabla, y la aprueba el jefe o subjefe de perfil de Científicos, pero aún no se puede pedir. Llega en el Sprint 4 con las bandas de los actuadores (RF-055).
- *Cuentas y niveles.* Los tipos de alta, baja y modificación de cuentas y el cambio de nivel existen pero aún no se usan (RF-082 a RF-086, Sprint 4).
- *Prioridad «crisis».* Aparece en las historias de usuario, pero depende del flujo de crisis (RF-081), que sigue abierto.
- *Valores 480 y 60.* Falta confirmarlos.
- *Identidad del usuario.* Los procedimientos se fían del id que reciben desde el usuario de BD del perfil, así que alguien de ese perfil podría pasar el id de un compañero. Lo documentan las pruebas de RF-079. Queda como riesgo conocido para el Sprint 4.

= 7. Pruebas

#table(
  columns: (auto, 1fr),
  table.header([*Archivo*], [*Qué prueba*]),
  [`test_rf075_solicitudes.py`], [Crear, ver y cancelar],
  [`test_rf076_aprobaciones.py`], [Regla N+1 y decisiones],
  [`test_rf077_permisos.py`], [Fases, un solo uso, caducidad y tiempo agotado],
  [`test_rf078_mis_solicitudes.py`], [Estado y fase en «Mis solicitudes»],
  [`test_rf078_por_aprobar.py`], [Pantalla «Por aprobar»],
  [`test_rf078_permisos.py`], [Pantalla «Mis permisos activos»],
  [`test_rf079_abuso_solicitudes.py`], [Intentos de saltarse las reglas],
)
