// Umbrales, bandas y respuesta (RF-045)
// Generar: typst compile umbrales-bandas-respuesta.typ Umbrales-bandas-respuesta.pdf
#import "plantilla-modelos.typ": *

#show table: it => block(breakable: false, it)

#show: documento.with(cabecera: "Proyecto de Ingeniería I · RF-045",
                      titulo: "Umbrales, bandas y respuesta")

Los valores que usa la planta para avisar y para limitar los actuadores, y qué se hace
cuando salta una alerta. Los datos salen de la BD (`variable`, `actuador` y `parametro`).
El diseño está en `Diseno-alertas.pdf` y `Diseno-actuadores.pdf`; quién ve y quién actúa,
en `Reglas-acceso.pdf`.

== 1. Umbrales de las variables

Cada variable tiene un rango normal (`minimo_normal` y `maximo_normal`). Con él se calculan
tres zonas:

#tabla(
  columnas: (1fr, 2.4fr, 1.2fr),
  cabeceras: ("Zona", "Cuándo", "En el panel"),
  mono-primera: false,
  ([*Normal*], [Dentro del rango y lejos de los límites.], [Verde, «Normal»]),
  ([*Aviso*], [Dentro del rango, a menos del 10 % del ancho del rango de un límite.],
   [Ámbar, «Cerca del límite»]),
  ([*Alarma*], [Fuera del rango.], [Rojo, «Fuera de rango»]),
)

- El 10 % es `porcentaje_aviso` en la tabla `parametro`. El ancho del rango es
  `maximo_normal - minimo_normal`.
- Los límites se cuentan como normales y el aviso es estricto: en el caudal (8–15), 8,69
  es aviso y 8,70 es normal; 15 es aviso y 15,01 es alarma.
- La llama no tiene rango: 1 es alarma y 0 es normal.

#tabla(
  columnas: (1.6fr, 1fr, 0.9fr, 1.3fr, 1.3fr),
  cabeceras: ("Variable", "Sector", "Rango", "Aviso por debajo de", "Aviso por encima de"),
  mono-primera: false,
  ("Temperatura interior (°C)", "3 · Crítico", "40–70", "43", "67"),
  ("Humedad interior (%)", "3 · Crítico", "30–50", "32", "48"),
  ("Temperatura ambiente (°C)", "2 · Científico", "18–26", "18,8", "25,2"),
  ("Humedad ambiente (%)", "2 · Científico", "40–60", "42", "58"),
  ("Calidad del aire (ppm)", "2 · Científico", "400–900", "450", "850"),
  ("Caudal de agua (L/min)", "2 · Científico", "8–15", "8,7", "14,3"),
  ("Detector de llama", "3 · Crítico", "—", "—", "—"),
)

== 2. Cuándo se crea una alerta

+ Cada lectura nueva pasa por el trigger `detectar_alerta`. Si está en aviso o en alarma,
  crea una alerta `pendiente`.
+ Solo hay una alerta activa por variable: las lecturas malas siguientes no crean otra.
+ Si un aviso pasa a alarma, la misma alerta sube a alarma. No vuelve a bajar.
+ Cuando la alerta se resuelve, la siguiente lectura mala crea una nueva.
+ Los sensores en mantenimiento no generan alertas, salvo el detector de llama, que avisa
  siempre.

*Tiempos.* El simulador mete una lectura de cada sensor cada 5 s. La pantalla de alertas y
los avisos de la cabecera se consultan cada segundo, y el panel cada 5 s. Una alarma tarda
en verse alrededor de un segundo (RNF-11).

== 3. Bandas de los actuadores

La consigna va de 0 a 100 %. Cada actuador tiene tres bandas (`max_normal` y
`max_restringida` en `actuador`):

#tabla(
  columnas: (1.2fr, 0.9fr, 0.9fr, 1fr, 0.9fr, 1fr),
  cabeceras: ("Actuador", "Normal", "Restringida", "Prohibida", "Velocidad", "De 0 a normal"),
  mono-primera: false,
  ("Turbina", "0–70", "71–90", "91–100", "2 puntos/s", "35 s"),
  ("Bomba de agua", "0–80", "81–95", "96–100", "5 puntos/s", "16 s"),
  ("Humidificador", "0–60", "61–85", "86–100", "10 puntos/s", "6 s"),
)

- *Normal:* el usuario la envía tras confirmar.
- *Restringida:* solo con una solicitud de acción restringida aprobada, que da un permiso de
  un solo uso para ese valor (RF-058).
- *Prohibida:* se rechaza siempre.
- Entre dos órdenes al mismo actuador hay que esperar 20 s (`espera_consigna_s`) y que
  haya dejado de moverse.
- La barrera no tiene bandas: solo abre (100) o cierra (0).

== 4. Respuesta

Las alertas solo informan: ninguna mueve un actuador sola. La respuesta la dan las personas
desde «Avisos y alarmas» (Científicos y Seguridad; Tech no tiene la pantalla).

#tabla(
  columnas: (0.9fr, 3fr),
  cabeceras: ("Alerta", "Qué se hace"),
  mono-primera: false,
  ([*Aviso*], [Un jefe se lo asigna a un empleado del sector. El empleado mira la tendencia
    en «Histórico» y, si hace falta, ajusta un actuador dentro de la banda normal.]),
  ([*Alarma*], [Igual, pero además sale en rojo («Alarma: …») en la cabecera de quien la
    ve, en cualquier pantalla, hasta que se resuelve. Si hay que revisar el sensor, el encargado crea
    desde la alerta una solicitud de revisión ligada a ella.]),
  ([*Fuego*], [Sale «Fuego · Sector…» en la cabecera de los tres perfiles mientras dure.
    La alarma la gestionan solo el jefe y el subjefe de perfil de Seguridad.]),
  ([*Detector averiado*], [Un Tech del sector del detector lo pone en mantenimiento sin
    solicitud y con motivo; se avisa a los jefes de Seguridad y de Tech. Aunque esté en
    mantenimiento, el fuego sigue avisando.]),
)

*Ciclo de una alerta:* `pendiente` → (Asignar) → `en_curso` → (Terminada) → `por_revisar`
→ (Resolver) → `resuelta`. Desde `por_revisar` el jefe puede devolverla a `en_curso` con un
motivo. Solo se resuelve si la última lectura es normal, y nadie revisa su propio trabajo.

#nota[Qué hacer en una crisis (evacuación, avisos fuera de la app) es un punto abierto del
proyecto y no está en la app.]

== 5. Dónde se cambian los valores

#tabla(
  columnas: (1.4fr, 1.6fr, 1.6fr),
  cabeceras: ("Valor", "Dónde está", "Script"),
  mono-primera: false,
  ("Rango normal", [`variable.minimo_normal` y `maximo_normal`], [`005_datos_planta.sql`]),
  ("Porcentaje del aviso", [`parametro` (`porcentaje_aviso`)], [`010_solicitudes.sql`]),
  ("Bandas y velocidad", [`actuador.max_normal`, `max_restringida` y `velocidad`],
   [`017_actuadores.sql`]),
  ("Espera entre órdenes", [`parametro` (`espera_consigna_s`)], [`017_actuadores.sql`]),
)

Por ahora se cambian en los scripts y con el reset. La pantalla de Tech para cambiarlos con
una solicitud (HU-27, «Configuración») no está hecha.
