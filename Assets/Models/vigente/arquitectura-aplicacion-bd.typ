// Arquitectura aplicación–base de datos (RF-011, al día en el Sprint 4 con RF-024)
// Generar: dot -Tsvg arquitectura.dot -o arquitectura.svg
//          typst compile arquitectura-aplicacion-bd.typ Arquitectura-aplicacion-BD.pdf
#import "plantilla-modelos.typ": *

#show: documento.with(cabecera: "Proyecto de Ingeniería I · RF-011 · RF-024", titulo: "Diseño de la arquitectura aplicación–base de datos")

Arquitectura en el Sprint 4. La aplicación de escritorio se conecta directamente a MariaDB por TLS; no hay servicio intermedio entre la aplicación y la base de datos. La aplicación no lee tablas: solo llama a procedimientos almacenados, con un usuario de BD para el login y otro para cada perfil.

== 1. Diagrama de arquitectura

#block(stroke: 0.5pt + linea, radius: 3pt, inset: 6pt, image("arquitectura.svg", width: 100%))
#nota[En rojo, `repositorio.py` y las llamadas de la aplicación. Discontinuas: el simulador. Punteadas: configuración y scripts.]

== 2. Componentes

#tabla(
  columnas: (1fr, 1.25fr, 2.2fr),
  cabeceras: ("Componente", "Tecnología", "Responsabilidad"),
  mono-primera: false,
  ([*Aplicación*], "Python, PySide6", "Interfaz y lógica, organizada en MVC (RF-012). Se ejecuta en el equipo del usuario."),
  ([`repositorio.py`], "PyMySQL", [Único módulo con SQL. La app solo hace `CALL`. Las tres funciones del simulador usan `a3i_simulador`. Consultas parametrizadas.]),
  ([`config.py`], "python-dotenv", [Lee del `.env` las contraseñas de los usuarios de BD y `DB_SSL_CA`. El `.env` no se sube al repositorio.]),
  ([*MariaDB*], [BD `a3i`, `a3i_lecturas` y `a3i_auditoria`], [Tablas en la sección 3.]),
  ([*Procedimientos*], [`db/007` a `db/019`], [Los únicos que leen y cambian las tablas de la app. Lista por script en `db/README.md`, apartado «Scripts».]),
  ([*Triggers*], [`db/007`, `011`, `012`, `024`], [Sección 4.]),
  ([*TLS*], [`db/008_tls.sql`, `generar_certificados.sh`], [CA propia. La app verifica el certificado y el host.]),
  ([`simulador.py`], "Python", [Herramienta aparte. Cada `SEGUNDOS_SIMULADOR` (5 s) mete una lectura de cada variable y mueve los actuadores hacia su consigna. Con `--sin-actuadores`, solo lecturas.]),
)

== 3. Bases de datos y tablas

#tabla(
  columnas: (1fr, 1.2fr, 2.1fr),
  cabeceras: ("Sistema", "Tablas", "Script"),
  mono-primera: false,
  ([Usuarios y sectores], [`sector`, `usuario`], [`db/001`]),
  ([Planta], [`dispositivo`, `sensor`, `actuador`, `variable`], [`db/004`; bandas y velocidad, `db/017`]),
  ([Lecturas], [`a3i_lecturas.lectura`], [`db/004`]),
  ([Solicitudes y permisos], [`parametro`, `solicitud`, `objetivo_solicitud`, `aprobacion`], [`db/010`; consigna del objetivo, `db/019`]),
  ([Alertas], [`alerta`], [`db/011`]),
  ([Notificaciones], [`notificacion`], [`db/012`]),
  ([Auditoría], [`a3i_auditoria.registro`], [`db/024`]),
)
#nota[Todas en `a3i` salvo `lectura` y `registro`, que van en su propia BD. Columnas y dominios en `Modelo-relacional.png` y `Diccionario-dominios.pdf`.]

== 4. Triggers

#tabla(
  columnas: (1.1fr, 1fr, 2.3fr),
  cabeceras: ("Trigger", "Cuándo", "Qué hace"),
  ("validar_lectura", [`BEFORE INSERT` en `lectura` (`db/007`)], "Rechaza las lecturas con valores físicamente imposibles."),
  ("detectar_alerta", [`AFTER INSERT` en `lectura` (`db/011`)], "Crea o sube la alerta de la variable si la lectura está cerca o fuera de su rango."),
  ("notificar_bloqueo", [`AFTER UPDATE` en `usuario` (`db/012`)], "Al bloquearse una cuenta, avisa a los jefes y subjefes de perfil de Seguridad y del perfil de la cuenta."),
  ("registro_sin_cambios", [`BEFORE UPDATE` en `registro` (`db/024`)], "Rechaza cualquier cambio del registro de auditoría."),
  ("registro_sin_borrados", [`BEFORE DELETE` en `registro` (`db/024`)], "Rechaza cualquier borrado del registro de auditoría."),
)

== 5. Usuarios de la base de datos

#tabla(
  columnas: (1.1fr, 1.6fr, 2.3fr),
  cabeceras: ("Usuario", "Para qué", "Qué puede hacer"),
  ("a3i_login", "Login, antes de autenticar.", [`EXECUTE` en los 4 procedimientos de login del `db/007`.]),
  ("a3i_cientificos", "Sesión de un científico.", [`EXECUTE` en los procedimientos de su sesión, más las órdenes a los actuadores.]),
  ("a3i_seguridad", "Sesión de Seguridad.", [`EXECUTE` en los procedimientos de su sesión.]),
  ("a3i_tech", "Sesión de Tech.", [Igual que `a3i_seguridad`.]),
  ("a3i_simulador", [Simulador (`db/006`).], [`SELECT` en `a3i.variable`, `INSERT` en `a3i_lecturas.lectura` y `EXECUTE` en `actualizar_actuadores` (`db/018`).]),
  ("root", "Administración.", [Solo para ejecutar los scripts de `db/`.]),
)
#nota[La lista de procedimientos de cada usuario está en `db/README.md`, apartado «Usuarios de BD». Los usuarios de la app y el del simulador tienen `REQUIRE SSL`: sin TLS no pueden entrar. Ningún usuario de la app tiene permisos en `a3i_auditoria`.]

== 6. Seguridad

- Cada procedimiento de datos comprueba que el usuario esté activo y que el usuario de BD que llama (`USER()`) sea el de su perfil.
- Qué ve y qué puede hacer cada usuario sigue la regla de `Reglas-acceso.pdf`.
- TLS con CA propia: se verifica el certificado y el host, y los usuarios de la app tienen `REQUIRE SSL`.
- Todas las consultas son parametrizadas (RNF-04).
- Contraseñas con Argon2id. En las acciones críticas (RF-059) la app vuelve a pedir la contraseña y la comprueba con Argon2id antes de llamar al procedimiento. Los fallos cuentan como en el login.
- El registro de auditoría no se puede cambiar ni borrar fila a fila, tampoco como root. Root sí puede vaciarlo con `TRUNCATE` o borrarlo con `DROP`.
- *Riesgo conocido:* los procedimientos se fían del `p_id_usuario` que pasa la app. Quien tenga la contraseña de un usuario de BD de perfil (en el `.env`) podría actuar como otro usuario del mismo perfil. Se cierra con RF-013, fuera de este sprint.

== 7. Decisiones

- *Conexión directa, sin servicio intermedio entre la aplicación y la base de datos:* acordado en la revisión del 31/10 y ampliado el 03/11 a todo el proyecto. En una red cerrada ese servicio no aporta lo suficiente.
- *Control de acceso en la BD:* la app no puede leer tablas aunque tenga un fallo; la regla se aplica en los procedimientos.
- *`repositorio.py` como punto único de cambio:* si cambia la forma de acceder a los datos, solo cambia ese módulo.
- *Auditoría en una BD aparte:* sin permisos para la app, nadie puede escribir registros falsos desde ella.
