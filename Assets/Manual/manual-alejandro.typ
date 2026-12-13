// Manual de usuario (RF-037): sesión, panel de planta, histórico, avisos y alarmas,
// aviso de fuego, detector de llama, estado de los equipos y configuración
// Generar: typst compile --root ../.. manual-alejandro.typ Manual-alejandro.pdf
#import "../Models/vigente/plantilla-modelos.typ": *

#show table: it => block(breakable: false, it)

#show: documento.with(cabecera: "Proyecto de Ingeniería I · Manual de usuario",
                      titulo: "Sesión, panel, histórico, alertas, llama y equipos")

Cómo se usan las pantallas de los RF-002, 007, 008, 009, 019, 032, 034, 035, 040, 042, 043,
048 a 052 y 091.
Las capturas son de las cuentas de prueba de `db/README.md` con datos de prueba. Qué
valores disparan un aviso o una alarma está en `Umbrales-bandas-respuesta.pdf`.

== 1. Entrar y salir

Escribe tu usuario y tu contraseña y pulsa «Iniciar sesión». La app abre la ventana de tu
perfil, con tu menú.

#align(center, image("capturas/alejandro/login.png", width: 75%))

#tabla(
  columnas: (1.8fr, 2fr),
  cabeceras: ("Mensaje", "Cuándo"),
  mono-primera: false,
  ("Usuario o contraseña incorrectos.", "Falla el usuario o la contraseña. No dice cuál de los dos."),
  ("Tu cuenta se ha bloqueado por demasiados intentos fallidos.",
   "Al quinto intento fallido. Para desbloquearla hace falta una solicitud."),
  ("No se ha podido conectar. Inténtalo más tarde.", "No hay conexión con la base de datos."),
  ("La sesión se ha cerrado por inactividad.", "Después de 10 minutos sin tocar la app."),
)

*Cabecera.* Arriba a la derecha salen tu nombre, tu perfil, tu nivel y tu rango, y el botón
«Cerrar sesión», que vuelve al inicio de sesión. Si se pierde la conexión, sale «Sin conexión
· Reintentando…» y la app vuelve a intentarlo sola.

*Tamaño de la ventana.* La ventana se abre al tamaño de la pantalla si es más pequeña que
la app y se puede hacer más pequeña. Si una pantalla no cabe, sale una barra para
desplazarse.

== 2. Panel de planta

*Quién lo ve:* Científicos. Es la primera pantalla. Los empleados ven las variables de su
sector; los jefes y subjefes de perfil, las de sus sectores hasta su nivel. El detector de
llama lo ven todos.

#image("capturas/alejandro/panel-planta.png", width: 100%)

Cada tarjeta enseña el valor de la última lectura, su rango normal y la hora. Se actualiza
cada 5 segundos («Última actualización» arriba a la derecha).

#tabla(
  columnas: (1fr, 2.6fr),
  cabeceras: ("Etiqueta", "Qué significa"),
  mono-primera: false,
  ([*Normal* (verde)], "Dentro del rango."),
  ([*Cerca del límite* (ámbar)], "Dentro del rango, pero cerca de uno de los límites: es un aviso."),
  ([*Fuera de rango* (rojo)], "Ha pasado un límite: es una alarma."),
  ([*Fuego detectado* (rojo)], "El detector de llama ve fuego. Si no, «Sin fuego» y «Normal»."),
  ([*Sin datos* (gris)], "Todavía no hay lecturas de esa variable."),
)

Al lado puede salir una segunda etiqueta con el estado del equipo que mide la variable
(sección 7): *Equipo a revisar* (ámbar), *En mantenimiento* o *Sin conexión* (gris). Si el
equipo funciona bien no sale nada.

== 3. Histórico

*Quién lo ve:* Científicos, con las mismas variables que su panel.

#image("capturas/alejandro/historico.png", width: 100%)

+ Elige la variable en el desplegable.
+ Elige las fechas en «Desde» y «Hasta» y pulsa «Consultar», o pulsa «Últimas 24 h»,
  «7 días» o «30 días». Al entrar ya salen las últimas 24 h.
+ La gráfica enseña la media de cada tramo, la banda entre el mínimo y el máximo y el rango
  normal con líneas discontinuas. En la llama enseña si hubo fuego.
+ La tabla de abajo tiene los mismos datos. Se ordena pulsando en la cabecera de una columna.
+ «Exportar CSV» guarda lo que se está viendo en un archivo `.csv`.

#tabla(
  columnas: (1.8fr, 2fr),
  cabeceras: ("Mensaje", "Cuándo"),
  mono-primera: false,
  ("La fecha de inicio tiene que ser anterior a la de fin.", "«Desde» es posterior a «Hasta»."),
  ("No hay lecturas entre esas fechas.", "El periodo no tiene datos."),
  ("Histórico exportado a …", "El CSV se ha guardado."),
  ("No se ha podido guardar el archivo.", "No se puede escribir en la carpeta elegida."),
)

== 4. Avisos y alarmas

*Quién la ve:* Científicos y Seguridad. Cada uno ve las alertas de las variables que ve
en su panel; Seguridad, solo las del detector de llama. Tech no tiene esta pantalla.

#image("capturas/alejandro/alertas.png", width: 100%)

Las alertas se ordenan en tres columnas, con las alarmas (rojo) encima de los avisos (ámbar):

- *To do:* pendientes, sin nadie asignado.
- *Doing:* asignadas. Las que el encargado ya ha terminado llevan la marca «Por revisar».
- *Done:* resueltas, en gris. El desplegable elige el periodo: últimas 24 h, 7 días o 30 días.

La pantalla se actualiza cada segundo. Al pulsar una alerta, a la derecha sale el detalle
(variable, sector, tipo, estado, valor, fecha, rango normal, encargado y, si la devolvieron,
el motivo) y los botones que tocan en ese estado.

=== Botones

#{
  set text(size: 8.5pt)
  tabla(
    columnas: (0.9fr, 1.2fr, 1.4fr, 2fr),
    cabeceras: ("Botón", "Quién", "Qué pasa", "Al pulsar"),
    mono-primera: false,
    ([*Asignar*], "Los jefes que gestionan la alerta", [To do → Doing],
     "Eliges a quién se la asignas de una lista con los empleados del sector."),
    ([*Terminada*], "Solo el encargado", [Queda «Por revisar»], "Pide confirmación."),
    ([*Crear solicitud*], "Solo el encargado", "Crea una solicitud de revisión del sensor ligada a la alerta",
     [Pide prioridad, motivo y duración (60 min por defecto). La solicitud sigue su camino
      en «Mis solicitudes».]),
    ([*Resolver*], "Los jefes que gestionan la alerta", [Doing → Done], "Pide confirmación."),
    ([*Devolver*], "Los jefes que gestionan la alerta", "Vuelve al encargado",
     "Pide el motivo, que es obligatorio. El encargado lo ve en el detalle."),
  )
}

Gestionan la alerta los jefes y subjefes del sector y los jefes y subjefes de perfil que
ven ese sector. Las del detector de llama, solo el jefe y el subjefe de perfil de Seguridad.

Si no puedes usar un botón, sale apagado. Al pasar el ratón por encima dice por qué:

#tabla(
  columnas: (1.6fr, 2fr),
  cabeceras: ("Motivo", "Cuándo"),
  mono-primera: false,
  ("Solo los jefes que gestionan esta alerta", "No eres uno de esos jefes."),
  ("Solo el encargado de la alerta", "La alerta es de otra persona."),
  ("No puedes revisar tu propio trabajo", "Eres el encargado y además jefe: la tiene que revisar otro."),
  ("La variable sigue fuera de rango", "La última lectura no es normal: todavía no se puede resolver."),
)

#image("capturas/alejandro/alertas-encargado.png", width: 100%)
#nota[Lo que ve la encargada (`cientifico1`) con su alerta elegida: solo puede darla por
terminada o pedir una solicitud.]

Al acabar, debajo del detalle sale «Alerta asignada.», «Alerta terminada: queda por
revisar.», «Alerta resuelta.», «Alerta devuelta al encargado.» o «Solicitud de revisión
creada.». Si otra persona la ha cambiado a la vez, sale un error como «Solo se asignan las
pendientes» o «La alerta ha cambiado; vuelve a cargarla», y la pantalla se pone al día.

== 5. Avisos de la cabecera

Se ven desde cualquier pantalla y se actualizan cada segundo.

#image("capturas/alejandro/cabecera-seguridad.png", width: 100%)

- *Fuego · Sector…* (rojo): el detector de llama ve fuego ahora. Lo ven los tres perfiles.
  Al pulsarlo lleva a «Avisos y alarmas»; a Tech, a «Dispositivos». Desaparece cuando
  deja de haber fuego, aunque la alarma siga sin resolver.
- *Alarma: …* (rojo): las variables con una alarma sin resolver. Lo ven Científicos y
  Seguridad, y lleva a «Avisos y alarmas».
- *N avisos* (blanco): solo los jefes y subjefes de perfil. Cuenta las cuentas bloqueadas y
  los cambios en el detector de llama sin leer. Si todos son de cuentas, dice «N cuentas
  bloqueadas».

Al pulsar «N avisos» sale la lista. «Marcar como leído» quita cada aviso de la lista.

#align(center, image("capturas/alejandro/dialogo-avisos-llama.png", width: 65%))

== 6. Dispositivos (Tech) y detector de llama

*Quién la ve:* Tech. Es su primera pantalla: la tarjeta del detector de llama y el estado de
los equipos de su sector (sus jefes de perfil, de los sectores hasta su nivel).

#image("capturas/alejandro/dispositivos-mantenimiento.png", width: 100%)

*Detector de llama sin solicitud.* Un Tech del sector del detector puede ponerlo en
mantenimiento o volver a marcarlo como operativo sin pedir una solicitud (por ejemplo, para
cambiar el sensor). La caja solo sale si el detector es de tu sector.

+ Pulsa «Poner en mantenimiento» o «Marcar operativo». El del estado que ya tiene sale
  apagado.
+ Escribe el motivo y acepta. Es obligatorio y queda guardado.
+ Sale «Detector en mantenimiento. Se ha avisado a los jefes.» (o «Detector operativo…») y
  el estado del equipo cambia.

A los jefes y subjefes de perfil de Seguridad y de Tech les llega un aviso con el motivo y
quién lo hizo. *Con el detector en mantenimiento, el fuego se sigue avisando.*

#tabla(
  columnas: (1.8fr, 2fr),
  cabeceras: ("Mensaje", "Cuándo"),
  mono-primera: false,
  ("El motivo es obligatorio.", "Se ha aceptado sin escribir nada."),
  ("El detector ya está en ese estado", "Otra persona lo ha cambiado antes."),
  ("Solo puedes cambiar los detectores de llama de tu sector", "El detector no es de tu sector."),
  ("No se ha podido conectar. Inténtalo más tarde.", "No hay conexión con la base de datos."),
)

El resto de equipos sigue necesitando una solicitud para cambiar su estado.

== 7. Estado de los equipos

Cada equipo (sensor o actuador) tiene un estado. Lo ven Tech, en «Dispositivos», y el resto
de perfiles, en la tarjeta de cada variable.

#tabla(
  columnas: (1fr, 2.6fr),
  cabeceras: ("Estado", "Qué significa"),
  mono-primera: false,
  ([*Operativo* (verde)], "Funciona bien."),
  ([*A revisar* (ámbar)], "Alguien ha avisado de que algo va mal. Tiene una solicitud de revisión."),
  ([*Mantenimiento* (gris)], "Tech está trabajando en él."),
  ([*Sin conexión* (gris)], [Es un sensor operativo que lleva más de tres intervalos sin mandar
    lecturas (15 s con los sensores de la maqueta). Vuelve a «Operativo» solo cuando llega una
    lectura.]),
)

#image("capturas/alejandro/panel-estado-equipos.png", width: 100%)
#nota[`cientifico1` con el caudalímetro marcado a revisar y el sensor de calidad del aire sin
mandar lecturas. El valor que se ve es la última lectura que llegó.]

=== Marcar a revisar

*Quién:* todos los perfiles, desde su primera pantalla (botón «Marcar a revisar», arriba a
la derecha). Científicos y Seguridad pueden marcar los equipos cuyo contenido ven; Tech, los
equipos de los que ve el estado. Solo se pueden marcar los equipos operativos o sin conexión.

+ Pulsa «Marcar a revisar».
+ Elige el equipo y escribe qué le pasa. El motivo es obligatorio.
+ Pulsa «OK». Sale «Equipo marcado a revisar. Se ha creado la solicitud de revisión n.º …».

#align(center, image("capturas/alejandro/dialogo-revision.png", width: 65%))

El equipo pasa a «A revisar» y la solicitud de revisión sigue su camino en «Mis solicitudes»,
como cualquier otra.

#tabla(
  columnas: (1.8fr, 2fr),
  cabeceras: ("Mensaje", "Cuándo"),
  mono-primera: false,
  ("No tienes equipos que se puedan marcar ahora.", "Todos los tuyos están a revisar o en mantenimiento."),
  ("El motivo es obligatorio.", "Se ha aceptado sin escribir nada."),
  ("El equipo ya está a revisar", "Otra persona lo ha marcado antes."),
  ("El equipo está en mantenimiento", "Tech lo ha puesto en mantenimiento mientras tanto."),
  ("No puedes marcar ese equipo", "El equipo ya no es de los que puedes marcar."),
)

=== Lista de equipos (Tech)

#image("capturas/alejandro/dispositivos-equipos.png", width: 100%)
#nota[Lo que ve el jefe de Tech (`jefe_tech`): todos los sectores. Un Tech empleado solo ve
los equipos de su sector.]

== 8. Configurar un equipo (Tech)

*Quién:* Tech, con el botón «Configurar equipo» de «Dispositivos». Sirve para cambiar el
rango normal de una variable (mínimo y máximo) o las bandas y la velocidad de un actuador. No
sirve para dar de alta equipos nuevos.

Hace falta un permiso: cada cambio necesita una solicitud «Cambio en un equipo» aprobada para
ese equipo.

+ En «Solicitudes y permisos», pestaña «Mis solicitudes», pide un «Cambio en un equipo» para el
  equipo y espera a que la aprueben.
+ En la pestaña «Mis permisos activos», pulsa «Iniciar» en ese permiso.
+ En «Dispositivos», pulsa «Configurar equipo». En el desplegable solo salen los equipos con un
  permiso en marcha. Al elegir uno, salen sus valores de ahora.
+ Cambia los valores y pulsa «OK». Sale «Cambio guardado. El permiso ya se ha usado.».

#align(center, image("capturas/alejandro/dialogo-configuracion.png", width: 50%))

El permiso es de un solo uso: el cambio lo cierra y guarda en la solicitud los valores de antes
y los de después. Para otro cambio hay que pedir otra solicitud. El permiso caduca cuando pasa
su duración.

#tabla(
  columnas: (1fr, 2.6fr),
  cabeceras: ("Campo", "Qué es"),
  mono-primera: false,
  ([*Mínimo normal* y *Máximo normal*], "El rango normal de la variable. Los avisos y alarmas se calculan con el rango nuevo."),
  ([*Fin de la banda normal*], "Hasta este porcentaje la consigna es libre."),
  ([*Fin de la banda restringida*], "Hasta aquí hace falta una solicitud. Por encima, prohibido."),
  ([*Velocidad*], "Cuántos puntos por segundo se mueve el actuador hacia la consigna (1 a 100)."),
)

#tabla(
  columnas: (1.8fr, 2fr),
  cabeceras: ("Mensaje", "Cuándo"),
  mono-primera: false,
  ("No tienes ningún permiso de cambio en marcha…", "No hay ningún permiso de cambio iniciado o ya ha caducado."),
  ("El mínimo tiene que ser menor que el máximo.", "Mínimo igual o mayor que el máximo."),
  ("La banda normal no puede acabar después de la restringida.", "La banda normal pasa a la restringida."),
  ("El permiso ya se ha usado", "Se ha usado mientras tenías el diálogo abierto."),
  ("No se ha podido conectar. Inténtalo más tarde.", "No hay conexión con la base de datos."),
)
