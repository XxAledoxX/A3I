// Reglas de acceso por perfil, sector y nivel (RF-025)
// Generar: typst compile reglas-acceso.typ Reglas-acceso.pdf
#import "plantilla-modelos.typ": *

#show: documento.with(cabecera: "Proyecto de Ingeniería I · RF-025 · RF-038 · RF-076", titulo: "Reglas de acceso")

Qué puede ver y qué puede hacer cada usuario sobre los dispositivos de la planta. Los valores de cada dato están en el diccionario de dominios. Estas reglas se implementan en la base de datos con vistas y procedimientos (RF-013) y se comprueban con las pruebas de permisos (RF-020).

== 1. Conceptos

#tabla(
  columnas: (0.8fr, 3fr),
  cabeceras: ("Concepto", "Qué decide"),
  mono-primera: false,
  ([*Perfil*], [*Qué tipo de información* ve el usuario: datos de planta (Científicos), seguridad física (Seguridad) o estado de los equipos (Tech).]),
  ([*Sector*], [*Sobre qué dispositivos* trabaja. Cada usuario y cada dispositivo pertenecen a un sector.]),
  ([*Nivel*], [*Si puede actuar*: hace falta un nivel mayor o igual que el del sector.]),
  ([*Rango*], [*Autoridad para aprobar* solicitudes (jefes y subjefes).]),
)

Cada dispositivo tiene *dos caras*:
- *Contenido*: lecturas, consignas, vídeo y estado de la barrera. Es del perfil responsable del sector (`sector.perfil`).
- *Estado del equipo*: operativo, a revisar, en mantenimiento o sin conexión. Es de Tech.

== 2. Regla

#block(fill: fondo, inset: 10pt, radius: 3pt, width: 100%, stroke: (left: 3pt + rojo))[
  #set text(font: "DejaVu Sans Mono", size: 8.5pt)
  *Ve el CONTENIDO* si:\
  #h(1em) visible_todos\
  #h(1em) O (usuario.perfil = sector.perfil\
  #h(3.2em) Y (mismo sector O jefe/subjefe de perfil con sector.nivel ≤ su nivel))

  *Ve el ESTADO del equipo* si:\
  #h(1em) usuario.perfil = tech\
  #h(1em) Y (mismo sector O jefe/subjefe de perfil con sector.nivel ≤ su nivel)

  *Actúa* si además:\
  #h(1em) usuario.nivel ≥ sector.nivel\
  #h(1em) (Tech, además, con un permiso de un solo uso de una solicitud aprobada)
]

- Un empleado ve el contenido de *su sector* si es de su perfil. Los jefes y subjefes de perfil ven además los otros sectores de su perfil hasta su nivel.
- Tech no ve el contenido de los sectores: ve y gestiona el estado de los equipos de su sector.
- Ver no basta para actuar: también hace falta el nivel del sector.

== 3. Excepciones

*Llama.*
- La ven todos. Un Tech asignado al sector crítico puede cambiar su *estado* (reparar, sustituir, mantenimiento) sin requisito de nivel ni solicitud. Cambiar su *configuración* sigue la regla normal (solicitud aprobada).
- Se compara siempre, aunque esté en mantenimiento: si detecta fuego, la alarma salta igual. La llama nunca se silencia.
- Sus alertas las gestionan solo el jefe y el subjefe de perfil de Seguridad.
- Cada cambio de estado de la llama se notifica al momento al jefe de Seguridad y al jefe de Tech, y queda en la auditoría.
Así un Tech no puede dejar ciego el detector de incendios.

*Barreras* (Sprint 4). Abrir exige una solicitud de quien pasa, si no tiene acceso al sector. Cerrar es libre.

== 4. Jefes

*Jefe o subjefe de sector.* Es jefe del sector al que pertenece. Ve lo mismo que un empleado de su sector; aprueba según la regla N+1.

*Jefe o subjefe de perfil.* Ve todos los sectores de su perfil hasta su nivel: el contenido y, en Tech, el estado de los equipos. Se le asigna el sector más alto de su perfil que permita su nivel; lo que ve de más se lo da el rango, no el sector. Así nadie ve un sector por encima de su nivel por la condición «mismo sector»: un subjefe de nivel 2 en el sector crítico vería el s3.

#tabla(
  columnas: (1fr, 1.5fr, 2.6fr),
  cabeceras: ("Perfil", "Sector asignado", "Aprueba"),
  mono-primera: false,
  ("Científicos", [`critico` (nivel 3)\ `cientifico` (nivel 2)], "Acciones técnicas restringidas y altas de su perfil (Sprint 4)."),
  ("Seguridad", raw("general"), [Accesos al sector crítico (nivel 4), niveles y «+x», y el nivel en las altas.]),
  ("Tech", [`critico` (nivel 3 o más)\ `cientifico` (nivel 2)], "Altas de su perfil (Sprint 4)."),
)
#nota[«+x»: subidas de nivel de un usuario. Son temporales y normalmente van asociadas a un ticket que el usuario debe resolver.]

#v(0.4em)
*Regla N+1.* Para autorizar el acceso a un sector de nivel N hace falta alguien de nivel N+1:

#tabla(
  columnas: (1fr, 3fr),
  cabeceras: ("Sector (nivel)", "Autoriza"),
  ("general (1)", "Jefe o subjefe de sector de Seguridad con nivel 2."),
  ("cientifico (2)", "Jefe o subjefe de sector de Científicos con nivel 3."),
  ("critico (3)", "Jefe o subjefe de perfil de Seguridad con nivel 4."),
)

== 5. Tabla de ejemplos

Casos para las pruebas de permisos (RF-020). «—» significa que no ve nada de ese grupo.

#{
  set text(size: 8pt)
  let si = text(fill: rgb("#1a7f37"), weight: "bold")[Ve y actúa]
  let estado = [Ve el estado; lo cambia con permiso]
  tabla(
    columnas: (1.25fr, 1.15fr, 1.15fr, 1.15fr, 0.95fr),
    cabeceras: ("Usuario", "Barrera, cámara (s1)", "Sensores, bomba, humidificador (s2)", "Interior, turbina (s3)", "Llama"),
    mono-primera: false,
    ([`cientifico1`\ niv 2, s2], "—", si, "—", "Ve"),
    ([Científico\ niv 3, s3], "—", "—", si, "Ve"),
    ([Jefe de Científicos\ niv 3, s3], "—", si, si, "Ve"),
    ([`seguridad1`\ niv 1, s1], [#si\ (barrera: ver excepciones)], "—", "—", "Ve"),
    ([`tech1`\ niv 1, s1], estado, "—", "—", "Ve"),
    ([Tech del sector crítico], "—", "—", estado, "Ve y cambia su estado sin solicitud"),
    ([Jefe de Tech\ niv 3, s3], estado, estado, estado, "Ve y cambia su estado sin solicitud"),
  )
}

== 6. Alertas

*Quién las ve.* La misma regla que el contenido: si ves la variable, ves sus alertas.

#tabla(
  columnas: (1fr, 3fr),
  cabeceras: ("Perfil", "Ve las alertas de…"),
  mono-primera: false,
  ("Científicos", "Las variables de su sector. Los jefes y subjefes de perfil, las de todos sus sectores hasta su nivel. También la llama."),
  ("Seguridad", "Solo la llama. El sector general no tiene variables."),
  ("Tech", "Ninguna lista de alertas. Le basta el estado de los equipos y la llama en su panel."),
  ("Con una solicitud vigente en otro sector", "También las de ese sector, mientras dure."),
)

*Quién las gestiona* (asignar, devolver y resolver):
- Los jefes y subjefes del sector y los jefes y subjefes de perfil que ven ese sector.
- Las alertas de la llama, solo el jefe y el subjefe de perfil de Seguridad.
- El empleado asignado la da por terminada y, si hay que tocar un equipo, abre una solicitud ligada a la alerta.
- A Tech no se le asignan alertas: entra siempre por solicitud.

Cada acción llama a un procedimiento que comprueba quién la pide (RF-013). El detalle está en `Diseno-alertas.pdf`.
