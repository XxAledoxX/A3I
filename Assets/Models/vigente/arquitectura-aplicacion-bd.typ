// Arquitectura aplicación–base de datos (RF-011, Sprint 2)
// Generar: dot -Tsvg arquitectura.dot -o arquitectura.svg
//          typst compile arquitectura-aplicacion-bd.typ Arquitectura-aplicacion-BD.pdf
#import "plantilla-modelos.typ": *

#show: documento.with(cabecera: "Proyecto de Ingeniería I · RF-011", titulo: "Diseño de la arquitectura aplicación–base de datos")

Arquitectura del Sprint 2. La aplicación de escritorio se conecta directamente a MariaDB por TLS; no hay servicio intermedio entre la aplicación y la base de datos. La aplicación no lee tablas: solo llama a procedimientos almacenados, con un usuario de BD distinto para el login y para cada perfil.

== 1. Diagrama de arquitectura

#block(stroke: 0.5pt + linea, radius: 3pt, inset: 6pt, image("arquitectura.svg", width: 100%))
#nota[En rojo, `repositorio.py` y las llamadas de la aplicación. Discontinuas: el simulador. Punteadas: configuración y scripts.]

== 2. Componentes

#tabla(
  columnas: (1fr, 1.25fr, 2.2fr),
  cabeceras: ("Componente", "Tecnología", "Responsabilidad"),
  mono-primera: false,
  ([*Aplicación*], "Python, PySide6", "Interfaz y lógica, organizada en MVC (RF-012). Se ejecuta en el equipo del usuario."),
  ([`repositorio.py`], "PyMySQL", [Único módulo con SQL. La app solo hace `CALL`; las dos funciones del simulador hacen `SELECT` en `variable` e `INSERT` en `lectura` con `a3i_simulador`. Consultas parametrizadas.]),
  ([`config.py`], "python-dotenv", [Lee del `.env` las contraseñas de los usuarios de BD y `DB_SSL_CA`. El `.env` no se sube al repositorio.]),
  ([*MariaDB*], [BD `a3i` y `a3i_lecturas`], [`a3i`: sector, usuario, dispositivo, sensor, actuador y variable. `a3i_lecturas`: lectura.]),
  ([*Procedimientos*], [`db/007_control_acceso.sql`], [Los únicos que leen y cambian las tablas. Cuatro para el login y tres de datos.]),
  ([*Trigger*], [`validar_lectura` (007)], "Rechaza las lecturas con valores físicamente imposibles."),
  ([*TLS*], [`db/008_tls.sql`, `generar_certificados.sh`], [CA propia. La app verifica el certificado y el host.]),
  ([`simulador.py`], "Python", [Herramienta aparte: mete una lectura de cada variable cada `SEGUNDOS_SIMULADOR` (5 s).]),
)

== 3. Usuarios de la base de datos

#tabla(
  columnas: (1.1fr, 1.6fr, 2.3fr),
  cabeceras: ("Usuario", "Para qué", "Qué puede hacer"),
  ("a3i_login", "Login, antes de autenticar.", [`EXECUTE` en `buscar_usuario`, `actualizar_intentos`, `registrar_fallo` y `actualizar_hash`.]),
  ("a3i_cientificos", "Sesión de un científico.", [`EXECUTE` en `ultimas_lecturas`, `estado_actuadores` y `estado_equipos`.]),
  ("a3i_seguridad", "Sesión de Seguridad.", [Igual que `a3i_cientificos`.]),
  ("a3i_tech", "Sesión de Tech.", [Igual que `a3i_cientificos`.]),
  ("a3i_simulador", [Simulador (`db/006`).], [`SELECT` en `a3i.variable` e `INSERT` en `a3i_lecturas.lectura`.]),
  ("a3i_app", "Heredado del Sprint 1.", "La app ya no lo usa; solo las pruebas."),
  ("root", "Administración.", [Solo para ejecutar los scripts de `db/`.]),
)
#nota[Los usuarios de la app y el del simulador tienen `REQUIRE SSL`: sin TLS no pueden entrar.]

== 4. Seguridad

- Cada procedimiento de datos comprueba que el usuario esté activo y que el usuario de BD que llama (`USER()`) sea el de su perfil.
- Qué ve y qué puede hacer cada usuario sigue la regla de `Reglas-acceso.pdf`.
- TLS con CA propia: se verifica el certificado y el host, y los usuarios de la app tienen `REQUIRE SSL`.
- Todas las consultas son parametrizadas (RNF-04).

== 5. Decisiones

- *Conexión directa, sin servicio intermedio entre la aplicación y la base de datos:* acordado en la revisión del 31/10 y ampliado el 03/11 a todo el proyecto. En una red cerrada ese servicio no aporta lo suficiente.
- *Control de acceso en la BD:* la app no puede leer tablas aunque tenga un fallo; la regla se aplica en los procedimientos.
- *`repositorio.py` como punto único de cambio:* si cambia la forma de acceder a los datos, solo cambia ese módulo.
