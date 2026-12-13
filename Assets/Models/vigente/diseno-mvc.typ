// Estructura MVC (RF-012, al día en el Sprint 4 con RF-024)
// Generar: dot -Tsvg mvc.dot -o mvc.svg
//          dot -Tsvg mvc-login.dot -o mvc-login.svg
//          dot -Tsvg mvc-refresco.dot -o mvc-refresco.svg
//          dot -Tsvg mvc-contrasena.dot -o mvc-contrasena.svg
//          typst compile diseno-mvc.typ Diseno-MVC.pdf
#import "plantilla-modelos.typ": *

#show: documento.with(cabecera: "Proyecto de Ingeniería I · RF-012 · RF-024", titulo: "Diseño de la estructura MVC")

Estructura de la aplicación de escritorio (PySide6) en el Sprint 4: login, ventana principal con las secciones de cada perfil, datos que se refrescan solos y acciones críticas que vuelven a pedir la contraseña. Las carpetas siguen el patrón Modelo–Vista–Controlador; la vista y el modelo nunca se importan entre sí.

== 1. Diagrama de capas

#align(center, block(stroke: 0.5pt + linea, radius: 3pt, inset: 6pt, image("mvc.svg", width: auto)))
#nota[Cada flecha va de quien llama a quien es llamado. Discontinua: arranque. Punteada: configuración. Los tres flujos tienen su diagrama en las secciones 3, 4 y 5.]

#tabla(
  columnas: (1fr, 2.6fr),
  cabeceras: ("Grupo del diagrama", "Qué incluye"),
  mono-primera: false,
  ([Ventanas], [`VentanaLogin`, `VentanaPrincipal` (menú de cada perfil, cabecera con avisos y «Sin conexión»).]),
  ([Paneles], [`PanelPlanta`, `PanelSeguridad`, `PanelEquipos`: el panel de inicio de cada perfil.]),
  ([Secciones], [`VistaHistorico`, `VistaAlertas`, `VistaActuadores` (con `IndicadorActuador`), `VistaSolicitudes`, `VistaPorAprobar`, `VistaPermisos`.]),
  ([Diálogos], [`DialogoContrasena`, `DialogoAvisos`.]),
  ([Refresco], [`ControladorPanel`, `ControladorAlertas`, `ControladorAvisos` y `Trabajador`.]),
  ([Controladores de sección], [`ControladorHistorico`, `ControladorSolicitudes`, `ControladorPorAprobar`, `ControladorPermisos`, `ControladorActuadores`.]),
)

== 2. Reglas de cada capa

#tabla(
  columnas: (0.9fr, 2fr, 1.7fr),
  cabeceras: ("Capa", "Qué hace", "Qué tiene prohibido"),
  mono-primera: false,
  ([*Modelo*\ `model/`], [Datos y lógica: autenticación, validación, exportación y llamadas a la BD.], "Importar PySide6 o mostrar nada en pantalla."),
  ([*Vista*\ `view/`], [Pintar widgets y emitir señales, p. ej. `login_pedido(login, contraseña)`.], "Importar el modelo o tomar decisiones."),
  ([*Controlador*\ `controller/`], "Recibir las señales, llamar al modelo y decidir qué vista mostrar.", "Hacer SQL o construir widgets."),
)

*Regla del hilo.* Lo que corre en el hilo de fondo solo recibe datos: `partial` sobre una función de módulo con ids o un `dict`. Nunca una lambda ni un método que capture la vista o el controlador. Si no, el hilo guarda una referencia a la pantalla y la app puede cerrarse de golpe.

== 3. Flujo del login

+ `VentanaLogin` emite `login_pedido` y `ControladorLogin.iniciar_sesion` lo recibe.
+ El controlador llama a `autenticacion.autenticar()`.
+ `autenticar` comprueba el formato con `validacion.login_valido()`.
+ Busca al usuario con `repositorio.buscar_por_login()`. Si falla, `registrar_fallo()`; si acierta, `conectar_perfil()` cambia al usuario de BD de su perfil.
+ `repositorio` hace `CALL` a los procedimientos de MariaDB.
+ `autenticar` devuelve un `Usuario` (sin el hash) o `None`.
+ `abrir_ventana_principal` abre `VentanaPrincipal`, le pasa valores sueltos con `mostrar_usuario()` y crea el controlador de cada sección que tiene el perfil.

#align(center, block(stroke: 0.5pt + linea, radius: 3pt, inset: 6pt, image("mvc-login.svg", width: auto)))

*Cierre por inactividad.* Al abrir la ventana principal arranca un temporizador de `MINUTOS_INACTIVIDAD`. `DetectorActividad`, un filtro de eventos de toda la app, lo reinicia con cada tecla, clic o rueda del ratón. Si vence, se cierra la sesión y el login dice «La sesión se ha cerrado por inactividad.».

== 4. Flujo del refresco

+ *R1.* `iniciar_refresco` crea un `ControladorPanel` con el panel de la ventana y `partial(repositorio.datos_panel, id_usuario)`.
+ *R2.* Un `QTimer` llama a `refrescar` cada `SEGUNDOS_REFRESCO`, que emite `pedir_datos`. Si la consulta anterior no ha terminado, no pide otra.
+ *R3.* El `Trabajador`, en un `QThread` aparte, llama a la función: lecturas, actuadores y equipos.
+ *R4.* El `Trabajador` emite `datos_listos` o, si falla, `fallo`.
+ *R5.* Con datos, el panel y la sección «Actuadores» los muestran y se quita el aviso. Con fallo, la cabecera enseña «Sin conexión», el panel se queda con los últimos datos y los actuadores se quedan en su última posición real.

#align(center, block(stroke: 0.5pt + linea, radius: 3pt, inset: 6pt, image("mvc-refresco.svg", width: 100%)))

`ControladorAlertas` y `ControladorAvisos` heredan de `ControladorPanel`: misma clase `Trabajador`, cada uno con su propio hilo.

#tabla(
  columnas: (1.1fr, 1.6fr, 1.6fr),
  cabeceras: ("Controlador", "Qué recibe el hilo", "Cada cuánto"),
  mono-primera: false,
  ([`ControladorPanel`], [`partial(datos_panel, id_usuario)`], [`SEGUNDOS_REFRESCO`]),
  ([`ControladorAlertas`], [`partial(_pedir_alertas, consulta)`; `consulta` es un `dict` con el usuario y las horas], [`SEGUNDOS_REFRESCO_ALERTAS` (1 s, RNF-11)]),
  ([`ControladorAvisos`], [`partial(_pedir_avisos, id_usuario)`; solo jefes y subjefes de perfil], [`SEGUNDOS_REFRESCO`]),
)

== 5. Acción crítica con contraseña (RF-059)

Aprobar una solicitud y dar una orden que usa un permiso de acción restringida vuelven a pedir la contraseña. Rechazar no la pide.

+ *A1.* La vista abre `DialogoContrasena` con `pedir_contrasena()`. Vacía, no se acepta. Devuelve `(comentario, contraseña)` o `None` si se cancela.
+ *A2.* La vista emite la señal con la contraseña, p. ej. `aprobacion_pedida(id, comentario, contraseña)`.
+ *A3.* El controlador (`ControladorPorAprobar` o `ControladorActuadores`) llama a `reautenticacion.comprobar()`.
+ *A4.* `comprobar` llama a `autenticacion.comprobar_contrasena()`, que verifica con Argon2id y devuelve un `Reautenticacion`: `CORRECTA`, `INCORRECTA` o `BLOQUEADA`. Los fallos cuentan como en el login.
+ *A5.* `CORRECTA`: el controlador llama al repositorio (`aprobar_solicitud`, `fijar_consigna`). `INCORRECTA`: la vista dice «Contraseña incorrecta» y no se hace nada.
+ *A6.* `BLOQUEADA`: `ControladorLogin.cuenta_bloqueada` cierra la sesión y el login dice «Tu cuenta se ha bloqueado por demasiados intentos fallidos.».

#align(center, block(stroke: 0.5pt + linea, radius: 3pt, inset: 6pt, image("mvc-contrasena.svg", width: auto)))

== 6. Decisiones de diseño

- *Todo el SQL en `repositorio.py`*, siempre con consultas parametrizadas (RF-014, RNF-04). La app solo hace `CALL`.
- *`autenticar()` devuelve un `Usuario` o `None`.* El hash nunca sale del modelo y el mensaje de error es siempre el mismo (RNF-19).
- *La vista no conoce `Usuario`:* el controlador le pasa valores sueltos y la vista los traduce a etiquetas (`cientificos` → «Científicos»).
- *Las consultas que se repiten van en un hilo aparte* para no congelar la ventana mientras espera a la BD. Las de las secciones, que pide el usuario, van en el hilo de la ventana.
- *La contraseña de las acciones críticas la comprueba la app*, con el mismo contador de fallos que el login.
- *Configuración en `config.py`* (lee `.env` con `python-dotenv`): contraseñas de los usuarios de BD y las constantes de tiempos, intentos y refresco. Los valores, en `config.py`.
