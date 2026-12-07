// Estructura MVC (RF-012, Sprint 2)
// Generar: dot -Tsvg mvc.dot -o mvc.svg
//          typst compile diseno-mvc.typ Diseno-MVC.pdf
#import "plantilla-modelos.typ": *

#show: documento.with(cabecera: "Proyecto de Ingeniería I · RF-012", titulo: "Diseño de la estructura MVC")

Estructura de la aplicación de escritorio (PySide6) en el Sprint 2: login contra MariaDB y panel de cada perfil que se refresca solo. Las carpetas siguen el patrón Modelo–Vista–Controlador; la vista y el modelo nunca se importan entre sí.

== 1. Diagrama de capas

#block(stroke: 0.5pt + linea, radius: 3pt, inset: 6pt, image("mvc.svg", width: 100%))
#nota[En rojo, el flujo del login (1–7). En azul, el refresco del panel (R1–R5). Discontinuas: arranque y aviso de conexión. Punteadas: configuración.]

== 2. Reglas de cada capa

#tabla(
  columnas: (0.9fr, 2fr, 1.7fr),
  cabeceras: ("Capa", "Qué hace", "Qué tiene prohibido"),
  mono-primera: false,
  ([*Modelo*\ `model/`], [Datos y lógica: autenticación, validación y llamadas a la BD.], "Importar PySide6 o mostrar nada en pantalla."),
  ([*Vista*\ `view/`], [Pintar widgets y emitir señales, p. ej. `login_pedido(login, contraseña)`.], "Importar el modelo o tomar decisiones."),
  ([*Controlador*\ `controller/`], "Recibir las señales, llamar al modelo y decidir qué vista mostrar.", "Hacer SQL o construir widgets."),
)

== 3. Flujo del login

+ `VentanaLogin` emite `login_pedido` y `ControladorLogin.iniciar_sesion` lo recibe.
+ El controlador llama a `autenticacion.autenticar()`.
+ `autenticar` comprueba el formato con `validacion.login_valido()`.
+ Busca al usuario con `repositorio.buscar_por_login()`. Si falla, `registrar_fallo()`; si acierta, `conectar_perfil()` cambia al usuario de BD de su perfil.
+ `repositorio` hace `CALL` a los procedimientos de MariaDB.
+ `autenticar` devuelve un `Usuario` (sin el hash) o `None`.
+ `abrir_ventana_principal` abre `VentanaPrincipal` y le pasa valores sueltos con `mostrar_usuario()`.

== 4. Flujo del refresco del panel

+ *R1.* `iniciar_refresco` crea un `ControladorPanel` con el panel de la ventana y `repositorio.datos_panel`.
+ *R2.* Un `QTimer` llama a `refrescar` cada `SEGUNDOS_REFRESCO` (5 s), que emite `pedir_datos`.
+ *R3.* El `Trabajador`, en un `QThread` aparte, llama a `datos_panel()`: lecturas, actuadores y equipos.
+ *R4.* El `Trabajador` emite `datos_listos` o, si la BD no responde, `fallo`.
+ *R5.* Con datos, el panel los muestra (`mostrar_lecturas`…) y se quita el aviso. Con fallo, `error_conexion` hace que `mostrar_sin_conexion` enseñe «Sin conexión» y el panel se queda con los últimos datos.

== 5. Decisiones de diseño

- *Todo el SQL en `repositorio.py`*, siempre con consultas parametrizadas (RF-014, RNF-04). La app solo hace `CALL`.
- *`autenticar()` devuelve un `Usuario` o `None`.* El hash nunca sale del modelo y el mensaje de error es siempre el mismo (RNF-19).
- *La vista no conoce `Usuario`:* el controlador le pasa valores sueltos y la vista los traduce a etiquetas (`cientificos` → «Científicos»).
- *Las consultas del panel van en un hilo aparte* para no congelar la ventana mientras espera a la BD.
- *Configuración en `config.py`* (lee `.env` con `python-dotenv`): contraseñas de los usuarios de BD, `MAX_INTENTOS_FALLIDOS = 5` y `SEGUNDOS_REFRESCO = 5`.
