// Manual de usuario (RF-037), con las partes de los tres
// Generar: typst compile --root ../.. manual-usuario.typ Manual-usuario.pdf
#import "../Models/vigente/plantilla-modelos.typ": *

// Poner en false lo que no llegue a development
#let con-registro = true       // RF-089
#let con-alarmas = true        // RF-071
#let con-configuracion = true  // RF-091
#let con-resoluciones = true   // RF-019
#let con-desbloqueo = true     // desbloqueo de cuentas por solicitud

#show table: it => block(breakable: false, it)
#show: documento.with(cabecera: "Proyecto de Ingeniería I · Equipo A3I",
                      titulo: "Manual de usuario")
#show heading.where(level: 1): it => {
  pagebreak(weak: true)
  block(below: 0.9em, text(15pt, weight: "bold", fill: rojo, it.body))
}
#show outline.entry.where(level: 1): set text(weight: "bold")
#set image(width: 100%)

#let captura(ruta, ancho: 100%) = align(center, image("capturas/" + ruta, width: ancho))
#let mensajes(..filas) = tabla(
  columnas: (1.7fr, 2fr), cabeceras: ("Mensaje", "Cuándo sale"), mono-primera: false, ..filas)

A3I es el panel de control de la maqueta de la central nuclear. Cada persona entra con su
cuenta y ve lo que le toca según su perfil (Científicos, Seguridad o Tech), su rango, su
nivel y su sector.

Primero está lo común a los tres perfiles y después lo de cada uno. Cada parte acaba con una
tabla de lo que cambia según el rango. Las capturas son de las cuentas de prueba, con datos
inventados. En el primer cuatrimestre la app no está conectada a la maqueta: las lecturas
también son inventadas.

#v(0.6em)
#text(12pt, weight: "bold")[Contenido]

#outline(title: none, depth: 2, indent: 1em)

= 1. Para los tres perfiles

== Abrir la app

Después de instalarla (está explicado en el `README.md`), ábrela desde la carpeta del proyecto:

- Arch y Mac: `./iniciar.sh`
- Windows: `iniciar.bat`

Se abre la app y, a la vez, el simulador que da las lecturas. Al cerrarla se paran los dos.

== Entrar y salir

Escribe tu usuario y tu contraseña y pulsa «Iniciar sesión». Se abre la ventana de tu perfil.

#captura("alejandro/login.png", ancho: 60%)

#mensajes(
  ("Usuario o contraseña incorrectos.", "Falla el usuario o la contraseña, o la cuenta está bloqueada o desactivada. No dice cuál."),
  ("Tu cuenta se ha bloqueado por demasiados intentos fallidos.",
   "Has fallado la contraseña al confirmar una acción y era el quinto fallo. Se cierra la sesión."),
  ("La sesión se ha cerrado por inactividad.", "Llevas 10 minutos sin tocar la app."),
  ("No se ha podido conectar. Inténtalo más tarde.", "No hay conexión con la base de datos."),
)

*Al quinto fallo la cuenta se bloquea.* Al entrar sale el mismo mensaje de siempre. Con la
cuenta bloqueada no se puede entrar, así que avisa a Tech en persona o por teléfono: es quien
pide el desbloqueo (parte 6).

Para salir, pulsa «Cerrar sesión» arriba a la derecha.

== La ventana

A la izquierda está el menú, con las pantallas de tu perfil. Arriba a la derecha salen tu
nombre, tu perfil, tu nivel y tu rango. En la cabecera aparecen también los avisos, estés en la
pantalla que estés:

#captura("alejandro/cabecera-seguridad.png")

#tabla(
  columnas: (1fr, 1.1fr, 2.2fr), cabeceras: ("Aviso", "Quién lo ve", "Qué significa"), mono-primera: false,
  ([*Fuego · Sector…*], "Todos", "El detector de llama ve fuego ahora. Al pulsarlo te lleva a «Avisos y alarmas» (Tech, a «Dispositivos»). Se quita cuando deja de haber fuego."),
  ([*Alarma: …*], "Científicos y Seguridad", "Variables con una alarma sin resolver. Lleva a «Avisos y alarmas»."),
  ([*N avisos*], "Jefes y subjefes de perfil", "Cuentas bloqueadas y cambios en el detector de llama. Está en la parte 5."),
  ([*Sin conexión · Reintentando…*], "Todos", "Se ha perdido la conexión. La app lo vuelve a intentar sola."),
)

#if con-resoluciones [Si la pantalla es pequeña, la ventana se abre a su tamaño y, cuando algo no
cabe, sale una barra para desplazarse.]

Las secciones «Cronología», «Niveles» y «Configuración» están en el menú, pero todavía no
tienen contenido.

== Pedir algo: Mis solicitudes

Lo que tu nivel no te deja hacer se pide con una solicitud. Si la aprueban, te da un permiso
*de un solo uso* y con tiempo limitado.

*Dónde está:* en «Mis solicitudes». Tech la tiene en «Solicitudes y permisos», en una pestaña.

#tabla(
  columnas: (1fr, 2.6fr), cabeceras: ("Perfil", "Qué puede pedir"), mono-primera: false,
  ("Científicos", "Revisión, acceso a un sector y acción restringida (parte 3)"),
  ("Seguridad", "Revisión y acceso a un sector"),
  ("Tech", "Cambio en un equipo, mantenimiento, revisión y acceso a un sector. Lo de las cuentas se pide en «Cuentas» (parte 6)"),
)

#captura("comun/solicitudes.png", ancho: 85%)

+ Elige el tipo, el sector y el dispositivo. El acceso a un sector no lleva dispositivo.
+ Elige la prioridad y la duración (60 minutos si no la cambias, 480 como mucho).
+ Escribe el motivo, que es obligatorio, y pulsa «Enviar».

Debajo está la lista con tus solicitudes y su estado. Mientras esté «Pendiente» se puede
«Cancelar». La lista no se actualiza sola: pulsa «Actualizar» para ver si ya te han contestado.
Las solicitudes de cuentas también salen aquí, con la cuenta en la columna «Dispositivo».

#mensajes(
  ("Solicitud enviada.", "Se ha creado."),
  ("Elige el tipo / el sector / el dispositivo", "Falta ese campo."),
  ("El motivo es obligatorio", "No has escrito el motivo."),
  ("La duración tiene que estar entre 1 y 480 minutos", "Has pedido más tiempo del permitido."),
  ("Ya tienes acceso a tu sector", "Has pedido acceso al sector en el que trabajas."),
  ("Solo se pueden cancelar las pendientes", "Alguien la ha decidido antes de que la cancelaras."),
)

== Usar un permiso: Mis permisos activos

Aquí están tus solicitudes aprobadas, hasta que las cierras.

#captura("comun/permisos.png")

+ *Iniciar.* Tienes 60 minutos desde que te lo aprueban; después caduca. Solo se inicia una vez.
+ Haz lo que pediste. «Fecha límite» dice hasta cuándo. Si se pasa la hora, sale «Tiempo agotado».
+ *Cerrar.* Escribe qué has hecho. Es obligatorio, también si se te ha agotado el tiempo.

#captura("comun/permisos-cerrar.png", ancho: 26%)

#mensajes(
  ("El permiso ha caducado", "No lo has iniciado a tiempo. Hay que pedirlo otra vez."),
  ("El permiso ya se ha usado", "Ya estaba iniciado."),
  ("La justificación es obligatoria", "Lo has cerrado sin escribir qué has hecho."),
)

== Avisar de un equipo que falla: Marcar a revisar

El botón «Marcar a revisar» está arriba, en la primera pantalla de cada perfil («Panel de
planta», «Cámaras» o «Dispositivos»).

#captura("alejandro/dialogo-revision.png", ancho: 42%)

Elige el equipo, escribe qué le pasa y acepta. El equipo pasa a «A revisar» y se crea sola una
solicitud de revisión a tu nombre. Solo salen los equipos que ves y que no están ya a revisar
o en mantenimiento.

#tabla(
  columnas: (1fr, 2.6fr), cabeceras: ("Estado", "Qué significa"), mono-primera: false,
  ([*Operativo*], "Funciona."),
  ([*A revisar*], "Alguien ha avisado de que falla."),
  ([*En mantenimiento*], "Tech está trabajando en él."),
  ([*Sin conexión*], "El sensor lleva más de 15 segundos sin mandar lecturas. Cuando llega una, vuelve solo a «Operativo»."),
)

#mensajes(
  ("No tienes equipos que se puedan marcar ahora.", "Todos los tuyos están a revisar o en mantenimiento."),
  ("El equipo ya está a revisar", "Otra persona lo ha marcado antes."),
)

#if con-registro [
== Ver lo que se ha hecho: Registro

Cada acción importante queda apuntada con la fecha, quién la hizo y el detalle. Es de solo
lectura: nadie puede cambiarla ni borrarla.

#captura("registro.png")

Al abrir salen los últimos 7 días. Para buscar otra cosa, rellena los filtros y pulsa «Buscar»:
el nombre de usuario exacto (vacío, todos), la acción y las fechas. Salen como mucho las 500
acciones más recientes. Cada búsqueda también queda apuntada.

#tabla(
  columnas: (0.8fr, 2.8fr), cabeceras: ("Perfil", "Qué ve, además de lo que hace su perfil"), mono-primera: false,
  ("Científicos", "Consignas, cambios de estado de los equipos, solicitudes de su perfil y gestión de alertas, menos las de la llama."),
  ("Seguridad", "Barrera, cámara, inicios de sesión fallidos, accesos a sectores y alertas de la llama. Los jefes y subjefes de perfil ven también los bloqueos, desbloqueos, bajas y reactivaciones de cuentas y los cambios de nivel."),
  ("Tech", "Las solicitudes de su perfil."),
)

#nota[Las alertas devueltas salen sin usuario. En los cambios de cuentas sale la cuenta
afectada, no quién hizo el cambio.]
]

= 2. Para Científicos y Seguridad

== Avisos y alarmas

Cuando una lectura se acerca a un límite se crea un *aviso* (ámbar), y cuando lo pasa, una
*alarma* (rojo). Cada uno ve las de las variables de su panel; Seguridad, solo las del detector
de llama. La pantalla se actualiza cada segundo.

#captura("alejandro/alertas.png", ancho: 85%)

- *To do:* pendientes, sin nadie asignado.
- *Doing:* asignadas. Si el encargado ya ha terminado, pone «Por revisar».
- *Done:* resueltas en las últimas 24 h, 7 días o 30 días.

Pulsa una alerta para ver a la derecha el detalle y los botones:

#tabla(
  columnas: (0.9fr, 1.2fr, 2.6fr), cabeceras: ("Botón", "Quién", "Qué hace"), mono-primera: false,
  ([*Asignar*], "Jefes que la gestionan", "Eliges a alguien del sector (en las de la llama, de Seguridad). Pasa a «Doing»."),
  ([*Terminada*], "El encargado", "La deja «Por revisar»."),
  ([*Crear solicitud*], "El encargado", "Pide una revisión del sensor. Sigue en «Mis solicitudes»."),
  ([*Resolver*], "Jefes que la gestionan", "La da por buena. Pasa a «Done»."),
  ([*Devolver*], "Jefes que la gestionan", "Vuelve al encargado con un motivo, que es obligatorio."),
)

La gestionan los jefes y subjefes del sector y los de perfil que ven ese sector. Las de la
llama, solo el jefe y el subjefe de perfil de Seguridad.

#captura("alejandro/alertas-encargado.png", ancho: 72%)
#nota[Lo que ve la encargada de una alerta: solo puede terminarla o pedir una solicitud.]

Si un botón está apagado, pasa el ratón por encima para ver por qué:

#tabla(
  columnas: (1.7fr, 2fr), cabeceras: ("Motivo", "Cuándo"), mono-primera: false,
  ("Solo los jefes que gestionan esta alerta", "No eres uno de ellos."),
  ("Solo el encargado de la alerta", "Está asignada a otra persona."),
  ("No puedes revisar tu propio trabajo", "Eres jefe y también el encargado: la revisa otro."),
  ("La variable sigue fuera de rango", "Todavía no se puede resolver."),
)

= 3. Científicos

== Panel de planta

Es la primera pantalla. Cada tarjeta enseña el valor de la última lectura, su rango normal y la
hora. Se actualiza cada 5 segundos.

#captura("alejandro/panel-planta.png", ancho: 85%)

#tabla(
  columnas: (1fr, 2.6fr), cabeceras: ("Etiqueta", "Qué significa"), mono-primera: false,
  ([*Normal* (verde)], "Dentro del rango."),
  ([*Cerca del límite* (ámbar)], "Dentro del rango, pero cerca de un límite."),
  ([*Fuera de rango* (rojo)], "Ha pasado un límite."),
  ([*Fuego detectado* (rojo)], "El detector de llama ve fuego."),
  ([*Sin datos* (gris)], "Todavía no hay lecturas."),
)

Si el equipo que mide la variable no está bien, sale al lado otra etiqueta: «Equipo a revisar»,
«En mantenimiento» o «Sin conexión». El valor que se ve es la última lectura que llegó.

#captura("alejandro/panel-estado-equipos.png", ancho: 72%)

== Histórico

Las lecturas guardadas, con las mismas variables que tu panel.

#captura("alejandro/historico.png", ancho: 85%)

+ Elige la variable.
+ Elige las fechas y pulsa «Consultar», o usa «Últimas 24 h», «7 días» o «30 días».
+ La gráfica enseña la media, la banda entre el mínimo y el máximo y, con líneas discontinuas,
  el rango normal. La tabla de debajo tiene los mismos datos.
+ «Exportar CSV» guarda lo que estás viendo en un archivo.

#mensajes(
  ("La fecha de inicio tiene que ser anterior a la de fin.", "Las fechas están al revés."),
  ("No hay lecturas entre esas fechas.", "Ese periodo no tiene datos."),
  ("No se ha podido guardar el archivo.", "No se puede escribir en esa carpeta."),
)

== Actuadores

Aquí se manejan la bomba de agua, el humidificador y la turbina. Solo ves los de tu sector; los
jefes y subjefes de perfil, los de los sectores hasta su nivel.

#captura("aaron/actuadores.png", ancho: 85%)

La *posición* es donde está ahora; la *consigna*, donde quieres que llegue. El arco enseña las dos.

+ Elige la consigna con la rueda o con «−» y «+», y pulsa «Enviar».
+ Confirma. El actuador se mueve poco a poco hasta ese valor.

Hay que esperar a que pare y dejar 20 segundos entre una orden y la siguiente. Hasta dónde se
puede llegar depende de la banda:

#tabla(
  columnas: (1.2fr, 1fr, 1.3fr, 1fr), cabeceras: ("Actuador", "Normal", "Restringida (ámbar)", "Prohibida (rojo)"), mono-primera: false,
  ("Bomba de agua", "0–80 %", "81–95 %", "96–100 %"),
  ("Humidificador", "0–60 %", "61–85 %", "86–100 %"),
  ("Turbina", "0–70 %", "71–90 %", "91–100 %"),
)

La banda normal es libre. La restringida necesita un permiso (siguiente apartado) y la prohibida
no se puede usar nunca.#if con-configuracion [ Tech puede cambiar estos límites, así que los de tu
pantalla mandan sobre los de la tabla.]

#captura("aaron/actuadores-aviso.png", ancho: 72%)

#mensajes(
  ("La banda restringida necesita una solicitud autorizada", "No tienes permiso para ese valor o ya lo has usado."),
  ("Tu permiso es para N %", "Tienes permiso, pero para otro valor."),
  ("Consigna en banda prohibida", "Ese valor no se puede usar."),
  ("El actuador todavía se está moviendo", "Espera a que pare."),
  ("Espera N s antes de dar otra orden", "No han pasado 20 segundos desde la última."),
)

== Acción restringida, paso a paso

Ejemplo: poner la bomba de agua al 90 %.

+ *Pídelo* en «Mis solicitudes»: tipo «Acción restringida», la bomba de agua y la consigna. Solo
  deja elegir valores de la banda restringida. El sector se pone solo.
+ *Espera a que lo apruebe* el jefe o subjefe de perfil de Científicos.
+ *Inícialo* en «Mis permisos activos», antes de 60 minutos.
+ *Da la orden* en «Actuadores». La tarjeta pone «Permiso para 90 %»: elige justo ese valor,
  pulsa «Enviar» y escribe tu contraseña.
+ *Ciérralo* en «Mis permisos activos» y escribe qué has hecho.

#captura("aaron/restringida-pedir.png", ancho: 72%)
#captura("aaron/restringida-permiso.png", ancho: 72%)
#captura("aaron/dialogo-contrasena.png", ancho: 42%)

El permiso da *una sola orden*. Cada contraseña mal escrita cuenta como un intento fallido, igual
que al entrar: al quinto se bloquea la cuenta y se cierra la sesión.

== Según tu rango

#tabla(
  columnas: (1fr, 2.8fr), cabeceras: ("Rango", "Qué ve y qué hace"), mono-primera: false,
  ("Empleado", "Su sector. Puede ser el encargado de una alerta."),
  ("Jefe o subjefe de sector", "Su sector. Además gestiona sus alertas y, si tiene un nivel más que el sector, aprueba sus solicitudes."),
  ("Jefe o subjefe de perfil", "Los sectores de Científicos hasta su nivel. Gestiona sus alertas, aprueba las acciones restringidas y el desbloqueo, la baja y la reactivación de las cuentas de Científicos, y recibe los avisos de las cuentas de su perfil."),
)

= 4. Seguridad

== Cámaras: la barrera

«Cámaras» es la primera pantalla. Tiene el detector de llama, la barrera y la cámara.

#captura("panel-seguridad.png", ancho: 85%)

*Abrir.* La barrera solo se abre para alguien con un permiso de acceso a un sector aprobado:

+ Pulsa «Abrir barrera». Sale la lista de permisos que se pueden usar, con la persona, el
  sector y la hora límite.
+ Elige el de quien va a pasar y pulsa «Abrir».

#captura("dialogo-accesos.png", ancho: 40%)

Cada permiso abre la barrera *una sola vez*. La persona sigue teniendo su permiso y lo cierra
como siempre.

*Cerrar.* Pulsa «Cerrar barrera». No hace falta ningún permiso.

#mensajes(
  ("No hay permisos de acceso aprobados para abrir la barrera.", "Nadie tiene un acceso aprobado y sin usar. Hay que pedirlo."),
  ("Este permiso ya ha abierto la barrera", "Ya se ha usado para abrir."),
  ("El permiso ha caducado", "No se inició en los 60 minutos."),
  ("El permiso ha agotado su tiempo", "Ya ha pasado su duración."),
  ("La barrera ya está abierta / cerrada", "No hace falta la orden."),
)

== Cámaras: el vídeo

Elige el giro (de −90° a 90°), la inclinación (de −30° a 30°) y el zoom (de 1x a 4x) y pulsa
«Mover cámara». Si la cámara no está operativa, sale «Sin señal».

#nota[Hasta el segundo cuatrimestre no hay cámara real: el vídeo es un dibujo del acceso, con la
barrera en su posición.]

#if con-alarmas [
== Puertas y accesos

Aquí salen las alarmas de la barrera y de la cámara, las de prioridad alta primero.

#captura("puertas-accesos.png")

#tabla(
  columnas: (1.2fr, 0.7fr, 2.3fr), cabeceras: ("Alarma", "Prioridad", "Cuándo salta"), mono-primera: false,
  ("Barrera en fallo", "Alta", "La barrera pasa a «A revisar»."),
  ("Cámara sin conexión", "Alta", "La cámara pasa a «Sin conexión». Con la cámara simulada no llega a pasar."),
  ("Intento de acceso denegado", "Media", "Se intenta abrir la barrera con un permiso que no vale. Cada intento da una alarma."),
)

Cuando te hayas ocupado de una, pulsa «Marcar como atendida». Queda apuntado quién y a qué hora,
y se sigue viendo abajo durante 24 horas. Si otro compañero se ha adelantado, sale «La alarma ya
está atendida».
]

== Según tu rango

#tabla(
  columnas: (1fr, 2.8fr), cabeceras: ("Rango", "Qué ve y qué hace"), mono-primera: false,
  ("Empleado", [Maneja la barrera y la cámara#if con-alarmas [ y atiende las alarmas de acceso]. Ve las alertas de la llama, pero no las gestiona.]),
  ("Jefe o subjefe de sector", "Lo mismo. Además, si tiene un nivel más que el sector general, aprueba sus solicitudes."),
  ("Jefe o subjefe de perfil", "Lo mismo. Además gestiona las alertas de la llama, aprueba el desbloqueo, la baja y la reactivación de las cuentas de Seguridad y recibe los avisos de todas las cuentas bloqueadas. Si tiene nivel 4, aprueba también lo del sector crítico y los cambios de nivel de cualquier cuenta."),
)

= 5. Jefes y subjefes

== Por aprobar

*Quién la ve:* jefes y subjefes de Científicos y de Seguridad, y los de perfil de Tech. Cada uno
ve solo lo que puede decidir:

#tabla(
  columnas: (1.7fr, 2fr), cabeceras: ("Solicitud", "Quién la decide"), mono-primera: false,
  ("Acceso, revisión, mantenimiento o cambio de equipo en el sector general o en el científico", "El jefe o subjefe de ese sector, con un nivel más que el sector."),
  ("Lo mismo en el sector crítico", "El jefe o subjefe de perfil de Seguridad con nivel 4."),
  ("Acción restringida", "El jefe o subjefe de perfil de Científicos con el nivel del sector o más."),
  ("Desbloqueo de cuenta", "El jefe o subjefe de perfil del perfil de esa cuenta, tenga el nivel que tenga."),
  ("Baja de usuario", "El jefe o subjefe de perfil del perfil de esa cuenta, tenga el nivel que tenga."),
  ("Reactivación de cuenta", "El jefe o subjefe de perfil del perfil de esa cuenta, tenga el nivel que tenga."),
  ("Cambio de nivel", "El jefe o subjefe de perfil de Seguridad con nivel 4."),
)

#captura("comun/por-aprobar.png", ancho: 85%)

#captura("aaron/por-aprobar-cuentas.png", ancho: 85%)
#nota[Lo que ve el jefe de perfil de Tech: las solicitudes de las cuentas de Tech. En la columna
«Dispositivo» sale la cuenta.]

- *Aprobar* pide un comentario, que es opcional, y tu contraseña.
- *Rechazar* pide solo el comentario.

#captura("comun/aprobar.png", ancho: 24%)

Con una aprobación basta. Nadie decide sobre sus propias solicitudes ni sobre las de su propia
cuenta. La lista no se actualiza sola: pulsa «Actualizar».

#mensajes(
  ("La solicitud ya no está pendiente", "Otro la ha decidido antes o la han cancelado."),
  ("No tienes autoridad para decidir esta solicitud", "Ya no te toca decidirla."),
  ("Contraseña incorrecta", "No se ha aprobado. Cuenta como intento fallido."),
)

== Avisos de cuentas y del detector de llama

*Quién los ve:* jefes y subjefes de perfil, con un botón en la cabecera que dice cuántos hay.

#tabla(
  columnas: (1.2fr, 2.4fr), cabeceras: ("Aviso", "A quién le llega"), mono-primera: false,
  ("Cuenta bloqueada", "A los jefes de su perfil y a los de Seguridad."),
  ("Cambio en el detector de llama", "A los jefes de Seguridad y a los de Tech, con el motivo y quién lo hizo."),
)

#captura("aaron/dialogo-avisos.png", ancho: 42%)

«Marcar como leído» quita el aviso de la lista, pero la cuenta sigue bloqueada. Para
desbloquearla, Tech lo pide y lo aprueba el jefe o subjefe de perfil de esa cuenta (parte 6).

= 6. Tech

== Dispositivos

Es la primera pantalla: el detector de llama y el estado de los equipos de tu sector.

#captura("alejandro/dispositivos-mantenimiento.png", ancho: 70%)

#if con-configuracion [
#captura("aaron/dispositivos-equipos.png", ancho: 70%)
#nota[Lo que ve el jefe de perfil de Tech: los equipos de todos los sectores.]
]

== Detector de llama sin solicitud

Si el detector es de tu sector, puedes cambiar su estado sin pedir permiso, por ejemplo para
cambiar el sensor:

+ Pulsa «Poner en mantenimiento» o «Marcar operativo».
+ Escribe el motivo, que es obligatorio, y acepta.

Se avisa a los jefes de Seguridad y de Tech. *Aunque esté en mantenimiento, el fuego se sigue
avisando.*

#mensajes(
  ("El motivo es obligatorio.", "No has escrito nada."),
  ("El detector ya está en ese estado", "Otra persona lo ha cambiado antes."),
  ("Solo puedes cambiar los detectores de llama de tu sector", "El detector es de otro sector."),
)

#if con-configuracion [
== Configurar un equipo

Para cambiar el rango normal de un sensor o las bandas y la velocidad de un actuador hace falta
un permiso:

+ Pide una solicitud «Cambio en un equipo» para ese equipo.
+ Cuando te la aprueben, iníciala en «Mis permisos activos».
+ En «Dispositivos», pulsa «Configurar equipo», cambia los valores y acepta.

#captura("alejandro/dialogo-configuracion.png", ancho: 36%)

Solo salen los equipos con un permiso en marcha. La velocidad son los puntos por segundo que se
mueve el actuador. No sirve para dar de alta equipos nuevos.

El cambio gasta el permiso y lo cierra solo: el valor de antes y el de después quedan guardados
como justificación.

#mensajes(
  ("No tienes ningún permiso de cambio en marcha…", "Falta pedirlo o iniciarlo."),
  ("El mínimo tiene que ser menor que el máximo.", "El rango del sensor está al revés."),
  ("La banda normal no puede acabar después de la restringida.", "Las bandas del actuador no cuadran."),
  ("Cambio guardado. El permiso ya se ha usado.", "Hecho. Para otro cambio hace falta otra solicitud."),
)
]

== Cuentas

*Quién:* cualquier usuario de Tech. Salen todas las cuentas y, en cada una, la última solicitud
que has pedido tú para ella.

#captura("aaron/cuentas.png")

#tabla(
  columnas: (1fr, 2.6fr), cabeceras: ("Columna", "Qué enseña"), mono-primera: false,
  ([*Cuenta*], "Activa (verde), Bloqueada (rojo) o Desactivada (gris)."),
  ([*Solicitud*], "«—» si no tienes ninguna en marcha para esa cuenta, «Esperando aprobación» o «Aprobada»."),
)

Lo que se puede pedir depende de cómo está la cuenta. Tu propia cuenta sale sin botones.

#tabla(
  columnas: (1fr, 2.6fr), cabeceras: ("Cuenta", "Botones"), mono-primera: false,
  ("Activa", "«Pedir baja» y «Pedir cambio de nivel»"),
  ("Bloqueada", "«Pedir desbloqueo» y «Pedir baja»"),
  ("Desactivada", "«Pedir reactivación»"),
)

Los cuatro se hacen igual. Por ejemplo, para desbloquear una cuenta:

+ *Pídelo.* Pulsa «Pedir desbloqueo», escribe el motivo, que es obligatorio, y elige la prioridad
  y la duración. En el cambio de nivel eliges también el nivel nuevo, de 1 a 4.
+ *Espera a que lo aprueben* en «Por aprobar» (parte 5). Mientras, pone «Esperando aprobación».
+ *Hazlo.* Cuando ponga «Aprobada», pulsa «Desbloquear» («Desactivar», «Reactivar» o «Cambiar
  nivel»), confirma y escribe tu contraseña. Solo puede hacerlo quien lo pidió.

#captura("aaron/pedir-desbloqueo.png", ancho: 42%)

El permiso se inicia y se cierra solo: no hace falta ir a «Mis permisos activos». Tienes 60
minutos desde que te lo aprueban; después caduca y hay que pedirlo otra vez. El cambio queda
guardado como justificación.

- *Desbloquear* y *reactivar* dejan la cuenta activa y con los intentos a 0.
- *Desactivar* vale para una cuenta activa o bloqueada.
- *Cambiar nivel* no deja bajar del nivel del sector de la cuenta.

Si están bloqueados el jefe y el subjefe de un mismo perfil, el desbloqueo lo hace quien
administra la base de datos.

#mensajes(
  ("Solicitud enviada. Falta que la apruebe el jefe o subjefe de perfil de la cuenta.", "Se ha creado la solicitud."),
  ("El motivo es obligatorio", "No has escrito el motivo."),
  ("Ya has pedido el desbloqueo / la baja / la reactivación de esta cuenta", "Ya tienes una esperando aprobación o aprobada para esa cuenta."),
  ("Ya has pedido un cambio de nivel para esta cuenta", "Lo mismo, con el cambio de nivel."),
  ("La cuenta no está bloqueada / no está desactivada / no está activa", "La cuenta ha cambiado mientras tenías la lista abierta."),
  ("La cuenta ya está desactivada", "Otra persona la ha desactivado antes."),
  ("La cuenta ya tiene ese nivel", "Has elegido el nivel que ya tiene."),
  ("El nivel no puede ser menor que el del sector de la cuenta", "No podría entrar en su propio sector."),
  ("El permiso ha caducado", "No lo has usado en los 60 minutos desde la aprobación."),
  ("No tienes un permiso para desbloquear esta cuenta", "Se ha acabado la duración del permiso. Igual con desactivar, reactivar y cambiar el nivel."),
  ("El permiso ya se ha usado", "Ya lo has usado antes."),
  ("Contraseña incorrecta", "No se ha hecho. Cuenta como intento fallido."),
  ("Cuenta desbloqueada. / Cuenta desactivada. / Cuenta reactivada. / Nivel cambiado.", "Hecho. El permiso queda cerrado."),
)

#nota[En el cambio de nivel, «Solicitud enviada» dice lo mismo, pero ese lo aprueba el jefe o
subjefe de perfil de Seguridad con nivel 4.]

== Según tu rango

#tabla(
  columnas: (1fr, 2.8fr), cabeceras: ("Rango", "Qué ve y qué hace"), mono-primera: false,
  ("Empleado", "Los equipos de su sector. Pide y hace los cambios de cuentas."),
  ("Jefe o subjefe de perfil", "Los equipos de los sectores hasta su nivel. Tiene «Por aprobar»: aprueba el desbloqueo, la baja y la reactivación de las cuentas de Tech. Recibe los avisos de las cuentas de Tech y del detector de llama."),
)

Las solicitudes de los equipos las deciden los jefes del sector donde están.
