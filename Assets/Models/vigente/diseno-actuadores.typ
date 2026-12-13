// Diseño de los actuadores: bandas, velocidad y órdenes (RF-046)
// Generar: typst compile diseno-actuadores.typ Diseno-actuadores.pdf
#import "plantilla-modelos.typ": *

#show: documento.with(cabecera: "Proyecto de Ingeniería I · RF-046", titulo: "Diseño de los actuadores")

Cómo se ordena una consigna a un actuador y cómo llega a ella. Las columnas están en `Diccionario-dominios.pdf` y la tabla, en `Diagrama-ER.png` y `Modelo-relacional.png`. Se crean en `db/017_actuadores.sql`.

== 1. Bandas de la consigna

Las bandas solo limitan por arriba:

#tabla(
  columnas: (0.8fr, 1.2fr, 2.4fr),
  cabeceras: ("Banda", "Consigna", "Qué pasa"),
  mono-primera: false,
  ([*Normal*], [0 a `max_normal`], [Se acepta.]),
  ([*Restringida*], [hasta `max_restringida`], [Solo con un permiso de `accion_restringida` en ejecución sobre ese actuador (RF-058).]),
  ([*Prohibida*], [por encima], [Siempre se rechaza.]),
)

#tabla(
  columnas: (1.2fr, 1fr, 1fr, 1fr, 1fr),
  cabeceras: ("Actuador", "Sector", "Normal", "Restringida", "Prohibida"),
  ("turbina", "critico", "0–70", "71–90", "91–100"),
  ("bomba_agua", "cientifico", "0–80", "81–95", "96–100"),
  ("humidificador", "cientifico", "0–60", "61–85", "86–100"),
)

- Los valores los fija el equipo para la maqueta. Se pueden cambiar en la BD (`max_normal` y `max_restringida`).
- La barrera y la cámara no tienen bandas: las dos columnas son NULL.

== 2. Velocidad

Cada actuador se mueve a su `velocidad`, en puntos de posición por segundo. Tiempo desde 0 hasta el final de la banda normal:

#tabla(
  columnas: (1.2fr, 1fr, 1fr, 1.4fr),
  cabeceras: ("Actuador", "Velocidad", "Normal", "Tiempo de 0 a normal"),
  ("turbina", "2", "70", "35 s"),
  ("bomba_agua", "5", "80", "16 s"),
  ("humidificador", "10", "60", "6 s"),
)

La barrera va a 25 puntos/s (la velocidad por defecto) y no tiene bandas: abre o cierra en 4 s.

Al añadir un actuador nuevo hay que fijar su velocidad y sus bandas. Si no, se mueve a 25 puntos/s y sin bandas.

== 3. Una orden a la vez

- Un actuador solo tiene una consigna. Mientras está `en_movimiento`, no acepta otra.
- Entre dos órdenes al mismo actuador pasan al menos 20 s (`espera_consigna_s`, RF-057). Se cuenta desde `fecha_consigna`.
- Cada orden guarda quién la dio (`id_usuario_consigna`) y cuándo (`fecha_consigna`).

== 4. Qué comprobará `fijar_consigna`

Las comprobaciones van en este orden. La primera que falla da el error y no cambia nada.

+ La cuenta está activa y el usuario de BD es el de su perfil.
+ El actuador está en su sector y su nivel le deja actuar (`Reglas-acceso.pdf`).
+ El actuador tiene bandas.
+ La consigna está entre 0 y 100.
+ El actuador no está en movimiento.
+ Han pasado `espera_consigna_s` segundos desde la orden anterior.
+ La banda: normal se acepta; restringida, solo con el permiso; prohibida, nunca.

Si pasa todo, guarda la consigna, `fecha_consigna` e `id_usuario_consigna`. El procedimiento se hace en RF-053.

== 5. Quién mueve la posición

- La aplicación solo cambia la consigna. Nunca toca la posición.
- El simulador llama a `actualizar_actuadores()` cada 5 s (`paso_simulador_s`). En cada paso acerca la posición a la consigna según la velocidad y pone `movimiento` a `en_movimiento` o a `inmovil`.
- Su usuario de BD solo puede ejecutar ese procedimiento. Nunca cambia la consigna.
- Cuando llegue la maqueta real, ese paso desaparece: la posición la da el equipo. La aplicación no cambia.

== 6. Mejora futura

- Bandas también por abajo. Ejemplo: con la bomba por debajo de 30 queda poca refrigeración.
- Una velocidad por defecto más lenta, o ninguna, para que un actuador nuevo no se mueva a 25 puntos/s sin que nadie lo decida.
