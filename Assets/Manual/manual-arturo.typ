// Manual de usuario (RF-037): aviso de cuentas bloqueadas, barrera, cámara y registro
// Generar: typst compile --root ../.. manual-arturo.typ Manual-arturo.pdf
#import "../Models/vigente/plantilla-modelos.typ": *

#show table: it => block(breakable: false, it)

#show: documento.with(cabecera: "Proyecto de Ingeniería I · Manual de usuario",
                      titulo: "Avisos, barrera, cámara, alarmas de acceso y registro")

Cómo se usan las pantallas de los RF-006, 064, 065, 069, 071 y 089. Las capturas son de la
cuenta `jefe_seg` (jefe de perfil de Seguridad) con datos de prueba.

== 1. Aviso de cuentas bloqueadas

*Quién lo ve:* los jefes y subjefes de perfil. Les llega el aviso de las cuentas de su
perfil y, a los de Seguridad, el de cualquier cuenta.

Una cuenta se bloquea al quinto intento fallido de inicio de sesión. Desde ese momento,
en la cabecera aparece un botón con el número de cuentas bloqueadas sin revisar. El
número se actualiza cada 5 segundos y el botón desaparece cuando no queda ninguna.

#image("capturas/cabecera-aviso.png", width: 100%)

Al pulsarlo se abre la lista con el nombre, el usuario y la hora del bloqueo. «Marcar
como leído» quita el aviso de la lista; la cuenta sigue bloqueada. Para desbloquearla
hace falta una solicitud.

#align(center, image("capturas/dialogo-avisos.png", width: 70%))

== 2. Barrera

*Quién la maneja:* Seguridad, desde «Cámaras». La barrera está en el sector general.

La tarjeta dice si la barrera está *Cerrada*, *Abierta* o *En movimiento*. La barrera
tarda unos segundos en llegar: la mueve el sistema de forma gradual.

#image("capturas/panel-seguridad.png", width: 100%)

*Abrir.* Solo se abre para dejar pasar a alguien que tiene un permiso de acceso a un
sector aprobado (solicitud de tipo «Acceso a un sector»):

+ Pulsa «Abrir barrera». Sale la lista de permisos que aún pueden usarse, con la persona,
  el sector y la hora límite.
+ Elige el de quien va a pasar y pulsa «Abrir» (o haz doble clic).

#align(center, image("capturas/dialogo-accesos.png", width: 60%))

Cada permiso abre la barrera *una sola vez*. Abrir no gasta el permiso de la persona:
lo sigue teniendo y lo cierra como siempre desde «Mis permisos activos».

*Cerrar.* Mientras la barrera se abre o está abierta, el botón pasa a «Cerrar
barrera». Cerrar no necesita permiso.

#tabla(
  columnas: (1.4fr, 2fr),
  cabeceras: ("Mensaje", "Qué significa"),
  mono-primera: false,
  ([No hay permisos de acceso aprobados para abrir la barrera.],
   [Nadie tiene ahora un acceso aprobado y sin usar. La persona tiene que pedirlo.]),
  ([Este permiso ya ha abierto la barrera], [Ese permiso ya se usó para abrir.]),
  ([El permiso ha caducado], [Se aprobó pero no se empezó a tiempo (60 min).]),
  ([El permiso ha agotado su tiempo], [Se empezó y ya ha pasado su duración.]),
  ([La barrera ya está abierta / cerrada], [No hace falta la orden.]),
)

== 3. Cámara

*Quién la ve y la mueve:* Seguridad, en la misma pantalla.

El vídeo se ve mientras la cámara está operativa; si no, sale «Sin señal». Arriba lleva
la hora y un punto rojo que parpadea. La barrera del vídeo está en su posición real.

Para orientarla, elige el giro (de −90° a 90°), la inclinación (de −30° a 30°) y el
zoom (de 1x a 4x) y pulsa «Mover cámara». Debajo se ve la orientación guardada.

#nota[Hasta el segundo semestre no hay cámara real: el vídeo es una escena dibujada. Si
se ponen fotos de la maqueta en `app/view/video/`, se ven en su lugar.]

== 4. Alarmas de acceso

*Quién las ve:* Seguridad, en «Puertas y accesos».

Hay tres tipos. Las dos primeras salen solas al cambiar el estado del equipo:

#tabla(
  columnas: (1.2fr, 0.8fr, 2.2fr),
  cabeceras: ("Alarma", "Prioridad", "Cuándo salta"),
  mono-primera: false,
  ([Cámara sin conexión], [Alta], [La cámara pasa a «Sin conexión».]),
  ([Barrera en fallo], [Alta], [La barrera pasa a «A revisar» o «Sin conexión».]),
  ([Intento de acceso denegado], [Media], [Se intenta abrir la barrera con un permiso que no
   vale: caducado, ya usado o terminado. Cada intento da una alarma.]),
)

Arriba salen las que están sin atender, las de prioridad alta primero. Cuando te hayas
ocupado de una, pulsa «Marcar como atendida»: queda apuntado quién y a qué hora, y la
alarma pasa abajo, donde se ve durante 24 horas. La lista se actualiza cada 5 segundos.

#image("capturas/puertas-accesos.png", width: 100%)

#nota[Si otro compañero ya la ha atendido, sale «La alarma ya está atendida» y la lista
se pone al día.]

== 5. Registro

*Quién lo ve:* todos, en «Registro». Es de solo lectura: nadie puede cambiar ni borrar
lo que hay apuntado.

Cada acción importante queda apuntada con la fecha, quién la hizo y el detalle. Cada
perfil ve su parte:

#tabla(
  columnas: (0.8fr, 2.6fr),
  cabeceras: ("Perfil", "Qué ve"),
  mono-primera: false,
  ([Científicos], [Lo que hacen, las consignas de los actuadores, los cambios de estado de
   los dispositivos y las solicitudes de su perfil, también las que han aprobado.]),
  ([Seguridad], [Lo que hacen y los accesos: barrera, cámara, inicios de sesión fallidos,
   alarmas de acceso y solicitudes de acceso a un sector. Los jefes y subjefes, además, los bloqueos y
   activaciones de cuentas y los cambios de nivel.]),
  ([Tech], [Lo que hacen y las solicitudes de su perfil.]),
)

#image("capturas/registro.png", width: 100%)

Al abrir la pantalla se ven los últimos 7 días. Para buscar otra cosa, rellena los filtros
y pulsa «Buscar»:

- *Usuario:* el nombre de usuario exacto (`seguridad1`). Vacío, todos.
- *Acción:* por ejemplo, «Abrir la barrera». «Todas», cualquiera.
- *Desde* y *Hasta:* días completos.

Se ven como mucho las 500 acciones más recientes; si salen 500, afina los filtros.
Cada búsqueda también queda apuntada en el registro.

#nota[Los cambios de estado de un dispositivo salen sin usuario y, en los cambios de
cuentas, sale la cuenta afectada: todavía no se guarda quién hace esos cambios.]
