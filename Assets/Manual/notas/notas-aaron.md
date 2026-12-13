# Notas para el manual (RF-037): actuadores, solicitudes y permisos

Datos sacados del código de `development`. Lo marcado [comprobar] no sale del código: hay que verlo en la app.

Cuentas de prueba: tabla «Usuarios de prueba» de `db/README.md`.

---

## 1. Actuadores

**Archivo:** `app/view/vista_actuadores.py`. Tarjeta: `TarjetaActuadorPlanta` (misma l.142). Indicador: `app/view/indicador_actuador.py`. Envío: `app/controller/controlador_actuadores.py`.

**Quién la ve:**
- Solo Científicos: menú Planta › «Actuadores» (`MENUS`, `ventana_principal.py:39`).
- Salen los actuadores que da `estado_actuadores` (`db/007_control_acceso.sql:99`): los de su sector o, si es jefe o subjefe de perfil, los de los sectores de su perfil con nivel igual o menor que el suyo.
- `cientifico1`: bomba de agua y humidificador. `jefe_cien`: además, la turbina.

**Qué muestra cada tarjeta:**
- Título: nombre y sector, como «Bomba de agua · Sector 2 · Científico» (`panel_seguridad.py:54`).
- Estado del equipo: Operativo, A revisar, En mantenimiento o Sin conexión (`panel_seguridad.py:10-13`). Sin datos: «Sin datos» (`panel_seguridad.py:26`).
- Movimiento: «Inmóvil» o «En movimiento» (`vista_actuadores.py:51-52`).
- Con un permiso en marcha: «Permiso para N %» (`vista_actuadores.py:240`).
- Arco de 0 a 100 con la posición y la consigna. Zona restringida en ámbar y prohibida en rojo (`indicador_actuador.py:31`).
- «Posición N %»: el valor real (`vista_actuadores.py:224`).
- «▲ Consigna N %»: la elegida en la rueda (`vista_actuadores.py:265`).
- Botones «−», «+» y «Enviar».

**Bandas** (`db/017_actuadores.sql:23-35`):

| Actuador | Normal | Restringida | Prohibida |
|---|---|---|---|
| Turbina | 0–70 | 71–90 | 91–100 |
| Bomba de agua | 0–80 | 81–95 | 96–100 |
| Humidificador | 0–60 | 61–85 | 86–100 |

**Pasos:**
1. Elegir la consigna con la rueda o con «−» y «+». [comprobar: si la rueda se mueve con la rueda del ratón o arrastrando]
2. Pulsar «Enviar».
3. Banda normal: sale «¿Poner la bomba de agua al 80 %?» (título «Enviar consigna») con Sí/No (`vista_actuadores.py:411`, `:426`).
4. Con permiso para ese valor: sale el cuadro de contraseña. Ver sección 5.
5. El actuador se mueve poco a poco hasta la consigna. La tarjeta se refresca cada 5 s (`config.SEGUNDOS_REFRESCO`).

**Aviso junto a los botones** (uno solo, `vista_actuadores.py:63-77`):

| Aviso | Cuándo |
|---|---|
| Prohibida | Consigna en la banda prohibida (l.68) |
| Restringida | Consigna en la banda restringida sin permiso para ese valor (l.70) |
| Espera a que pare | Cambio sin enviar mientras se mueve (l.72) |
| Espera N s | Falta tiempo para la siguiente orden (l.74) |
| Sin enviar | Consigna cambiada y no enviada (l.76) |

**Mensajes al pulsar «Enviar»** (arriba de la pantalla):

| Mensaje | Cuándo | Origen |
|---|---|---|
| La banda restringida necesita una solicitud autorizada | Restringida sin permiso | `vista_actuadores.py:35`, `db/018_consignas.sql:92` |
| Consigna en banda prohibida | Prohibida | `vista_actuadores.py:36`, `db/018_consignas.sql:75` |
| Tu permiso es para N % | Hay permiso, pero para otro valor | `vista_actuadores.py:41`, `db/018_consignas.sql:95` |
| El actuador todavía se está moviendo | En movimiento | `vista_actuadores.py:39`, `db/018_consignas.sql:104` |
| Espera N s antes de dar otra orden | Menos de 20 s desde la última orden (`espera_consigna_s`) | `vista_actuadores.py:40`, `db/018_consignas.sql:114` |
| El permiso ya se ha usado | El permiso ya dio su orden | `db/018_consignas.sql:99`, `:124` |
| No puedes manejar este actuador | No es de su sector ni de su alcance | `db/018_consignas.sql:63` |
| No se ha podido conectar. Inténtalo más tarde. | Sin conexión con la BD | `controlador_permisos.py:7` |
| No tienes actuadores a tu cargo. | Lista vacía | `vista_actuadores.py:30` |

**Capturas:**
- `actuadores.png`: cuenta `jefe_cien`, las tres tarjetas. Bomba de agua inmóvil en banda normal. Turbina en movimiento hacia su consigna.
- `actuadores-aviso.png`: cuenta `cientifico1`, bomba de agua con la rueda en 90 % sin enviar: aviso «Restringida» y zona ámbar.
- `actuadores-confirmar.png`: cuenta `cientifico1`, pregunta «¿Poner el humidificador al 50 %?».

**[comprobar]:**
- Si la rueda responde al ratón, al teclado o a los dos.
- Qué se ve con la BD caída: el código congela el dibujo en la última posición real (`vista_actuadores.py:375`).

---

## 2. Mis solicitudes y Nueva solicitud

**Archivo:** `app/view/vista_solicitudes.py`. Controlador: `app/controller/controlador_solicitudes.py`.

**Quién la ve:**
- Científicos y Seguridad: menú Gestión › «Mis solicitudes» (`ventana_principal.py:40`, `:45`).
- Tech: pestaña «Mis solicitudes» dentro de «Solicitudes y permisos» (`ventana_principal.py:272-279`).

**Tipos que puede pedir cada perfil** (`TIPOS_PERFIL`, `vista_solicitudes.py:38-42`):

| Perfil | Tipos |
|---|---|
| Tech | Cambio en un equipo, Mantenimiento, Revisión, Acceso a un sector |
| Científicos | Revisión, Acceso a un sector, Acción restringida |
| Seguridad | Revisión, Acceso a un sector |

**Formulario «Nueva solicitud»** (`vista_solicitudes.py:126-198`):
- Campos: Tipo, Sector, Dispositivo, Prioridad (Baja, Normal, Alta; por defecto Normal), Duración en minutos (por defecto 60), Motivo (texto de ayuda «Para qué hace falta»).
- Los desplegables empiezan en «---».
- «Acceso a un sector»: Dispositivo desactivado (l.245-248).
- «Acción restringida»: Sector desactivado, Dispositivo lista los actuadores con bandas que puede manejar y aparece «Consigna». Ver sección 5.
- Botón «Enviar».

**Lista «Mis solicitudes»** (`vista_solicitudes.py:200-233`):
- Columnas: Fecha, Tipo, Dispositivo, Sector, Estado, Aprobaciones y una sin título para el botón.
- Estado: Pendiente, Rechazada (rojo), Cancelada, Caducada. Las aceptadas enseñan su fase: Autorizada, En ejecución, Cerrada. «Tiempo agotado» si ya pasó la duración (l.45-57).
- Aprobaciones: «N de 1» (l.60, l.369).
- Pendientes: botón «Cancelar». Pregunta «¿Cancelar la solicitud?» (título «Cancelar solicitud») con Sí/No (l.72, l.394).
- Botón «Actualizar».

**Mensajes:**

| Mensaje | Cuándo | Origen |
|---|---|---|
| Solicitud enviada. | Creada | `vista_solicitudes.py:66` |
| Elige el tipo | Tipo en «---» | `vista_solicitudes.py:67` |
| Elige el sector | Sector en «---» | `vista_solicitudes.py:68` |
| Elige el dispositivo | Falta dispositivo | `vista_solicitudes.py:69` |
| Elige el actuador | Acción restringida sin actuador | `vista_solicitudes.py:70` |
| Todavía no has hecho ninguna solicitud. | Lista vacía | `vista_solicitudes.py:71` |
| Prioridad no válida | — | `db/013_procedimientos_solicitud.sql:20` |
| El motivo es obligatorio | Motivo vacío | `db/013_procedimientos_solicitud.sql:24` |
| La duración tiene que estar entre 1 y 480 minutos | Duración fuera de rango (`duracion_max_min`) | `db/013_procedimientos_solicitud.sql:31` |
| Tipo no disponible | Tipo no permitido al perfil | `db/013_procedimientos_solicitud.sql:59` |
| Sector no válido | — | `db/013_procedimientos_solicitud.sql:65` |
| Ya tienes acceso a tu sector | Acceso a su propio sector | `db/013_procedimientos_solicitud.sql:73` |
| El dispositivo no es de ese sector | — | `db/013_procedimientos_solicitud.sql:81` |
| Solo se pueden cancelar las pendientes | Cancelar una ya decidida | `db/013_procedimientos_solicitud.sql:117` |
| No se ha podido conectar. Inténtalo más tarde. | Sin conexión | `controlador_solicitudes.py:7` |

**Capturas:**
- `solicitudes.png`: cuenta `tech1`, formulario con «Mantenimiento», sector general y la barrera elegidos. En la lista, una pendiente con «Cancelar» y una autorizada.
- `solicitudes-acceso.png`: cuenta `seguridad1`, tipo «Acceso a un sector» con Dispositivo desactivado.

La lista se carga al entrar y con «Actualizar»; no se refresca sola (l.235-238).

---

## 3. Por aprobar

**Archivo:** `app/view/vista_por_aprobar.py`. Controlador: `app/controller/controlador_por_aprobar.py`.

**Quién la ve:**
- Científicos y Seguridad con rango de jefe o subjefe, de sector o de perfil (`SOLO_APROBADORES` y `RANGOS_APROBADOR`, `ventana_principal.py:79-80`).
- Tech no la tiene en el menú (`ventana_principal.py:47-50`).
- Cada uno ve solo lo que puede decidir (`puede_aprobar`, `db/014_aprobaciones.sql:12-46`):

| Solicitud | Quién decide |
|---|---|
| Acceso, revisión, mantenimiento o cambio de equipo en el sector crítico | Jefe o subjefe de perfil de Seguridad con nivel 4 (`jefe_seg`, `subjefe_seg`) |
| Lo mismo en otro sector de nivel N | Jefe o subjefe de ese sector, de su perfil, con nivel N+1 (`jefesector_cien` en el científico, `jefesector_seg` en el general) |
| Acción restringida | Jefe o subjefe de perfil de Científicos con nivel igual o mayor que el del sector (`jefe_cien`; `subjefe_cien` solo en el científico) |

Nadie decide sobre su propia solicitud. Con una decisión basta (`db/014_aprobaciones.sql:67`).

**Qué muestra:**
- Columnas: Fecha, Prioridad, Tipo, Solicitante, Sector, Dispositivo, Duración, Motivo y los botones (`vista_por_aprobar.py:24-25`).
- Primero las de prioridad alta, luego las más antiguas (`db/014_aprobaciones.sql:64`).
- Botones «Aprobar» y «Rechazar» en cada fila (l.121-128).

**Pasos:**
- Aprobar: cuadro «Aprobar solicitud» con «¿Aprobar la solicitud de <nombre>?», «Comentario (opcional):» y «Contraseña:». Ver sección 5 (`vista_por_aprobar.py:141-154`).
- Rechazar: cuadro «Rechazar solicitud» con la misma pregunta y solo «Comentario (opcional):». No pide contraseña (`vista_por_aprobar.py:148-160`).

**Mensajes:**

| Mensaje | Cuándo | Origen |
|---|---|---|
| Solicitud aprobada. | Aprobada | `vista_por_aprobar.py:28` |
| Solicitud rechazada. | Rechazada | `vista_por_aprobar.py:29` |
| No tienes solicitudes por aprobar. | Lista vacía | `vista_por_aprobar.py:27` |
| La solicitud ya no está pendiente | Otro la decidió antes o el solicitante la canceló | `db/014_aprobaciones.sql:98`, `:122` |
| No tienes autoridad para decidir esta solicitud | Ya no puede decidirla | `db/014_aprobaciones.sql:105` |
| No puedes decidir sobre tu propia solicitud | — | `db/014_aprobaciones.sql:95` |
| Contraseña incorrecta | Solo al aprobar | `reautenticacion.py:10` |
| No se ha podido conectar. Inténtalo más tarde. | Sin conexión | `controlador_por_aprobar.py:10` |

**Capturas:**
- `por-aprobar.png`: cuenta `jefe_cien`, dos o tres pendientes, una de ellas «Acción restringida» de `cientifico1` sobre la bomba de agua.
- `por-aprobar-rechazar.png`: el cuadro de Rechazar, solo con el comentario.

**Ojo:**
- La lista no enseña la consigna pedida en una acción restringida: `por_aprobar` no la devuelve (`db/014_aprobaciones.sql:49-67`). El jefe solo la ve si va en el motivo.
- La lista se carga al entrar y con «Actualizar»; no se refresca sola.

---

## 4. Mis permisos activos

**Archivo:** `app/view/vista_permisos.py`. Controlador: `app/controller/controlador_permisos.py`.

**Quién la ve:**
- Científicos y Seguridad: menú Gestión › «Mis permisos activos» (`ventana_principal.py:40`, `:45`).
- Tech: pestaña «Mis permisos activos» en «Solicitudes y permisos» (`ventana_principal.py:272-279`).
- Cada uno ve sus solicitudes aceptadas en fase Autorizada o En ejecución (`db/015_permisos.sql:99-118`).

**Qué muestra:**
- Columnas: Tipo, Sector, Dispositivo, Fase, Inicio, Fecha límite y el botón (`vista_permisos.py:24`).
- Fecha límite: si está autorizado, hasta cuándo se puede iniciar (60 min desde la aprobación, `plazo_inicio_min`); si está en ejecución, el inicio más la duración (`db/015_permisos.sql:105-106`).
- Fase «Tiempo agotado» si ya pasó la duración (`vista_permisos.py:118-119`).
- Autorizado: botón «Iniciar». En ejecución: botón «Cerrar» (`vista_permisos.py:134-147`).
- Botón «Actualizar».

**Pasos:**
1. «Iniciar»: pregunta «¿Iniciar el permiso? Solo se puede usar una vez.» (título «Iniciar permiso») con Sí/No (l.30, l.172).
2. «Cerrar»: cuadro «Cerrar permiso» con «Qué se ha hecho con el permiso:» y un texto de varias líneas (l.31, l.177).

**Mensajes:**

| Mensaje | Cuándo | Origen |
|---|---|---|
| Permiso iniciado. | Iniciado | `vista_permisos.py:27` |
| Permiso cerrado. | Cerrado | `vista_permisos.py:28` |
| No tienes permisos activos. | Lista vacía | `vista_permisos.py:26` |
| La justificación es obligatoria | Cerrar sin texto | `vista_permisos.py:29`, `db/015_permisos.sql:88` |
| El permiso ha caducado | No se inició a tiempo | `db/015_permisos.sql:41` |
| El permiso ya se ha usado | Ya iniciado | `db/015_permisos.sql:47`, `:56` |
| El permiso no está en ejecución | Cerrar uno que no está en marcha | `db/015_permisos.sql:82` |
| No se ha podido conectar. Inténtalo más tarde. | Sin conexión | `controlador_permisos.py:7` |

**Capturas:**
- `permisos.png`: cuenta `cientifico1`, un permiso autorizado con «Iniciar» y otro en ejecución con «Cerrar».
- `permisos-cerrar.png`: cuadro «Cerrar permiso» con una justificación escrita.

Un permiso con «Tiempo agotado» sigue en la lista hasta que se cierra (`db/015_permisos.sql:117`).

---

## 5. Acción restringida de principio a fin

Poner un actuador en un valor de su banda restringida (RF-058). Solo Científicos (`db/019_accion_restringida.sql:31-34`). Cuentas del ejemplo: `cientifico1` pide y `jefe_cien` aprueba.

**Pasos:**
1. **Pedir** (`cientifico1`, «Mis solicitudes»):
   - Tipo «Acción restringida».
   - Dispositivo: los actuadores con bandas que puede manejar (`actuadores_restringibles`, `db/019_accion_restringida.sql:78`).
   - Consigna: solo deja valores de la banda restringida, de `max_normal + 1` a `max_restringida` (`vista_solicitudes.py:300`). Bomba de agua: 81–95.
   - Prioridad, Duración, Motivo y «Enviar».
2. **Aprobar** (`jefe_cien`, «Por aprobar»): «Aprobar», comentario opcional y contraseña.
3. **Iniciar** (`cientifico1`, «Mis permisos activos»): «Iniciar» antes de 60 min.
4. **Dar la orden** (`cientifico1`, «Actuadores»):
   - La tarjeta enseña «Permiso para 90 %».
   - Poner la rueda en 90 % y «Enviar». Con el permiso, el aviso «Restringida» no sale (`vista_actuadores.py:56-60`).
   - Sale el cuadro de contraseña.
5. **Cerrar** (`cientifico1`, «Mis permisos activos»): «Cerrar» y la justificación.

El permiso da una sola orden. Después la tarjeta ya no enseña «Permiso para 90 %» (`db/007_control_acceso.sql:114`) y un segundo envío da «La banda restringida necesita una solicitud autorizada» (`vista_actuadores.py:35`). «El permiso ya se ha usado» (`db/018_consignas.sql:99`) solo sale si dos envíos se cruzan.

**Cuadro de contraseña** (`app/view/dialogo_contrasena.py`):
- Título «Enviar consigna». Pregunta «¿Poner la bomba de agua al 90 %? Se usará tu permiso.» (`vista_actuadores.py:414`, `:422`).
- En Aprobar, título «Aprobar solicitud» y además «Comentario (opcional):».
- Campo «Contraseña:» con los caracteres ocultos (`dialogo_contrasena.py:14`).
- Botones «Cancelar» y «Aceptar». Intro equivale a «Aceptar».
- Vacía: «Escribe la contraseña» y no se envía. No cuenta como intento fallido (`dialogo_contrasena.py:13`, `:76`).
- Mal: «Contraseña incorrecta» y no se hace la acción (`reautenticacion.py:10`).
- Cada contraseña mal cuenta como intento fallido. Al quinto se bloquea la cuenta, se cierra la sesión y el login dice «Tu cuenta se ha bloqueado por demasiados intentos fallidos.» (`controlador_login.py:27`, `:201-204`; `config.MAX_INTENTOS_FALLIDOS`). Los fallos del cuadro y los del login suman en el mismo contador (`app/model/autenticacion.py:93`).

**Mensajes propios de la acción restringida** (`db/019_accion_restringida.sql`):

| Mensaje | Cuándo | Línea |
|---|---|---|
| No autorizado | No es de Científicos | 33 |
| No puedes manejar este actuador | Actuador fuera de su alcance | 48 |
| Este actuador no se maneja desde aquí | Actuador sin bandas | 52 |
| Consigna en banda prohibida | Valor por encima de la restringida | 59 |
| En la banda normal no hace falta permiso | Valor dentro de la normal | 62 |

**Capturas:**
- `restringida-pedir.png`: cuenta `cientifico1`, formulario con «Acción restringida», bomba de agua y consigna 90 %.
- `restringida-permiso.png`: cuenta `cientifico1`, tarjeta de la bomba de agua con «Permiso para 90 %».
- `dialogo-contrasena.png`: cuadro «Enviar consigna» con la pregunta de la bomba de agua al 90 % y la contraseña escrita (oculta).
- `dialogo-contrasena-aprobar.png`: cuadro «Aprobar solicitud» de `jefe_cien`, con comentario.
- `restringida-usado.png`: cuenta `cientifico1`, segundo envío a 90 % con el mensaje «La banda restringida necesita una solicitud autorizada».

**[comprobar]:**
- Si hace falta un reset o datos preparados para tener a la vez un permiso autorizado y otro en ejecución en las capturas.
