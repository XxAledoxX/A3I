# Base de datos

`./instalar.sh` (o `instalar.bat`) crea el `.env`, los certificados y la BD de una vez: ver el [README](../README.md#instalación). Lo que sigue es para hacerlo a mano.

Para crear o resetear la BD:

1. Copia `.env.example` a `.env` y pon una contraseña distinta en cada `DB_PASSWORD...` (por ejemplo con `openssl rand -hex 24`).

   Para generarlas todas de una vez:

   ```
   for v in DB_PASSWORD_LOGIN DB_PASSWORD_CIENTIFICOS DB_PASSWORD_SEGURIDAD DB_PASSWORD_TECH DB_SIMULADOR_PASSWORD; do
       sed -i.bak "s/^$v=.*/$v=$(openssl rand -hex 24)/" .env
   done
   rm .env.bak
   ```

   Si ya tenías un `.env`, copia antes las líneas nuevas de `.env.example`: el bucle solo rellena las que existen.
2. Ejecuta `./db/reset_db.sh` y escribe la contraseña de root de MariaDB. Lanza `db/reset.py` con el Python del `.venv` (o `python3.14`).

Hay que repetirlo después de cada `git pull` que cambie algo en `db/`.

Si MariaDB se actualiza y el reset da `Column count of mysql.proc is wrong`, ejecuta `sudo mariadb-upgrade` y reinicia MariaDB (`sudo systemctl restart mariadb`). En Arch, todo con `sudo`, porque root entra por `unix_socket`.

## Scripts

El reset los ejecuta en orden de número. No hay 002.

| Nº | Archivo | Qué crea | RF |
|---|---|---|---|
| 001 | `001_esquema.sql` | BD `a3i` con las tablas `sector` y `usuario` | RF-022 |
| 003 | `003_datos_prueba.sql` | Sectores y usuarios de prueba | RF-022 |
| 004 | `004_esquema_planta.sql` | Dispositivos, sensores, actuadores y variables, y la BD `a3i_lecturas` con `lectura` | RF-027 |
| 005 | `005_datos_planta.sql` | Datos de partida de la planta | RF-028 |
| 006 | `006_lecturas_historico.sql` | Histórico de 30 días y el usuario `a3i_simulador` | RF-029 |
| 007 | `007_control_acceso.sql` | Usuarios de BD de la app y procedimientos del login y del panel | RF-013 |
| 008 | `008_tls.sql` | `REQUIRE SSL` para los usuarios de BD de la app | RF-016 |
| 009 | `009_historico.sql` | `historico_lecturas`: lecturas entre dos fechas, agrupadas en tramos | RF-033 |
| 010 | `010_solicitudes.sql` | Solicitudes, sus objetivos y aprobaciones, y parámetros. El tipo incluye `desbloqueo_cuenta` (RF-084) y `reactivacion_cuenta` (RF-083). El objetivo guarda el nivel pedido en un cambio de nivel (RF-026) | RF-074 |
| 011 | `011_alertas.sql` | Alertas, el trigger `detectar_alerta` y `alertas_usuario` | RF-039 |
| 012 | `012_notificaciones.sql` | Aviso a los jefes cuando se bloquea una cuenta | RF-006 |
| 013 | `013_procedimientos_solicitud.sql` | Crear, ver y cancelar solicitudes | RF-075 |
| 014 | `014_aprobaciones.sql` | Aprobar y rechazar solicitudes con la regla N+1 | RF-076 |
| 015 | `015_permisos.sql` | Permisos de un solo uso que caducan | RF-077 |
| 016 | `016_mis_solicitudes_fase.sql` | `mis_solicitudes` con la caducidad al día | RF-078 |
| 017 | `017_actuadores.sql` | Bandas, velocidad y última consigna de cada actuador | RF-046 |
| 018 | `018_consignas.sql` | Consignas de los actuadores y avance del simulador | RF-053, RF-054, RF-055, RF-057, RF-058 |
| 019 | `019_accion_restringida.sql` | Solicitud para poner un actuador en un valor de su banda restringida | RF-058 |
| 024 | `024_auditoria.sql` | BD `a3i_auditoria` con la tabla `registro`. Los triggers no dejan cambiar ni borrar filas | RF-087 |
| 030 | `030_cuentas.sql` | Desbloqueo de cuentas con un permiso de Tech de un solo uso (`permiso_cuenta`) | RF-084, RF-085 |
| 031 | `031_estado_cuentas.sql` | Desactivar y reactivar cuentas con el mismo permiso, y la lista de cuentas de Tech | RF-083 |
| 032 | `032_cambio_nivel.sql` | Cambio de nivel de una cuenta con el mismo permiso; lo aprueba Seguridad | RF-026 |

## Pruebas de restricciones

`tests/sql/` tiene inserciones que tienen que fallar por un CHECK, una UNIQUE o una PK. Cada archivo acaba con ROLLBACK y no deja datos. Después del reset:

```
sudo mariadb --force < tests/sql/pruebas_010.sql
sudo mariadb --force < tests/sql/pruebas_013.sql
sudo mariadb --force < tests/sql/pruebas_017.sql
sudo mariadb --force < tests/sql/pruebas_018.sql
sudo mariadb --force < tests/sql/pruebas_019.sql
sudo mariadb --force < tests/sql/pruebas_024.sql
sudo mariadb < tests/sql/pruebas_025.sql
sudo mariadb --force < tests/sql/pruebas_027.sql
sudo mariadb < tests/sql/pruebas_030.sql
sudo mariadb < tests/sql/pruebas_031.sql
sudo mariadb --force < tests/sql/pruebas_032.sql
```

En Mac con Homebrew, root entra con `mariadb`, sin `sudo`: `mariadb --force < tests/sql/pruebas_010.sql`.

`--force` sigue tras cada error. Cada inserción marcada con «FALLA» tiene que dar error con el nombre de su restricción.

## Usuarios de BD

La aplicación no lee las tablas: solo ejecuta procedimientos. Los usuarios de la app se crean en `db/007_control_acceso.sql` y `a3i_simulador`, en `db/006_lecturas_historico.sql`. Cada script da el `GRANT` de sus procedimientos.

| Usuario | Para qué | Puede ejecutar |
|---|---|---|
| `a3i_login` | Iniciar sesión | `buscar_usuario`, `registrar_fallo`, `actualizar_intentos`, `actualizar_hash` |
| `a3i_cientificos`, `a3i_seguridad`, `a3i_tech` | Datos tras el login, según el perfil | `ultimas_lecturas`, `estado_actuadores`, `estado_equipos`, `historico_lecturas`, `alertas_usuario`, `mis_notificaciones`, `marcar_notificacion_leida`, `crear_solicitud`, `mis_solicitudes`, `cancelar_solicitud`, `sectores`, `dispositivos_sector`, `por_aprobar`, `decidir_solicitud`, `mis_permisos_activos`, `iniciar_permiso`, `cerrar_permiso` |
| `a3i_cientificos` | Además, las órdenes a los actuadores | `fijar_consigna`, `crear_accion_restringida`, `actuadores_restringibles` |
| `a3i_seguridad` | Además, la barrera y la cámara (`db/023_barreras_camaras.sql`) | `accesos_autorizados`, `abrir_barrera`, `cerrar_barrera`, `estado_camara`, `mover_camara` |
| `a3i_cientificos`, `a3i_seguridad`, `a3i_tech` | El registro de auditoría (`db/026_consulta_registro.sql`) | `a3i_auditoria.consultar_registro` |
| `a3i_seguridad` | Además, las alarmas de acceso (`db/027_alarmas_acceso.sql`) | `alarmas_acceso`, `atender_alarma_acceso` |
| `a3i_tech` | Además, el desbloqueo de cuentas (`db/030_cuentas.sql`) | `crear_desbloqueo`, `desbloquear_cuenta` |
| `a3i_tech` | Además, desactivar y reactivar cuentas (`db/031_estado_cuentas.sql`) | `cuentas`, `crear_baja`, `crear_reactivacion`, `desactivar_cuenta`, `reactivar_cuenta` |
| `a3i_tech` | Además, el cambio de nivel (`db/032_cambio_nivel.sql`) | `crear_cambio_nivel`, `cambiar_nivel` |
| `a3i_simulador` | El simulador de lecturas (`db/006_lecturas_historico.sql`) | Solo `actualizar_actuadores`. Además, `SELECT` en `a3i.variable` e `INSERT` en `a3i_lecturas.lectura` |

Los procedimientos de datos solo devuelven algo si el usuario de BD que llama es el del perfil del usuario: desde DBeaver con root salen vacíos.

## Auditoría

`db/024_auditoria.sql` crea la BD `a3i_auditoria` con la tabla `registro` (RF-087). Solo admite INSERT y SELECT: dos triggers rechazan cualquier UPDATE o DELETE, también de root. Ningún usuario de la app tiene permisos en ella; las filas las meterán los triggers de RF-088. El reset la borra y la vuelve a crear con una primera fila, `crear_registro`.

`db/025_registro_acciones.sql` (RF-088) pone triggers en `actuador`, `camara`, `dispositivo`, `solicitud`, `aprobacion` y `usuario` que apuntan cada acción con quién la hizo. El autor sale de las columnas que ya lo guardan (`id_usuario_consigna`, `id_ejecutor`, `aprobacion.id_usuario`...). Los cambios de estado de los dispositivos apuntan quién los hace cuando pasan por un procedimiento (marcar a revisar o cambiar el detector de llama). Un cambio hecho directamente en la BD sale sin usuario. En los de cuentas sale la cuenta afectada, porque aún no se guarda quién los hace. Las lecturas y los movimientos del simulador no se apuntan.

`db/026_consulta_registro.sql` (RF-089) da `consultar_registro`: cada perfil ve su parte (HU-06), con filtros por usuario, acción y fechas, y la propia consulta queda apuntada.

## Lecturas

Cada lectura nueva pasa por el trigger de `db/011_alertas.sql`: crea un aviso si el valor está a menos del 10 % del ancho del rango de un límite y una alarma si se sale del rango o hay fuego (una sola alerta activa por variable). El reset trae las alertas del histórico, todas resueltas. Para ver alguna nueva: `python simulador.py --una-vez --fuera-de-rango`.

Cuando una cuenta se bloquea, el trigger de `db/012_notificaciones.sql` avisa al jefe y al subjefe de Seguridad y del perfil de la cuenta (RF-006). `tech_bloqueado` ya trae sus avisos.

El reset mete 30 días de histórico (`db/006_lecturas_historico.sql`): una lectura cada 15 min de cada variable, hasta la hora del reset. Hay dos fuegos (hace 12 y 4 días) y algunos valores fuera del rango normal.

Para que lleguen lecturas nuevas mientras la app está abierta, en otra terminal:

```
python simulador.py                   # una lectura de cada variable cada 5 s, hasta Ctrl+C
python simulador.py --fuera-de-rango  # cada vez, una variable fuera de su rango normal
python simulador.py --fuego           # el detector de llama marca fuego
```

## Usuarios de prueba

| Usuario | Contraseña | Perfil | Rango | Nivel | Sector |
|---|---|---|---|---|---|
| `cientifico1` | `Cientifico1.Prueba` | Científicos | Empleado | 2 | cientifico |
| `seguridad1` | `Seguridad1.Prueba` | Seguridad | Empleado | 1 | general |
| `tech1` | `Tech1.Prueba` | Tech | Empleado | 1 | general |
| `cientifico2` | `Cientifico2.Prueba` | Científicos | Empleado | 3 | critico |
| `jefesector_cien` | `Jefesector_cien.Prueba` | Científicos | Jefe de sector | 3 | cientifico |
| `subjefe_cien` | `Subjefe_cien.Prueba` | Científicos | Subjefe de perfil | 2 | cientifico |
| `jefe_cien` | `Jefe_cien.Prueba` | Científicos | Jefe de perfil | 3 | critico |
| `jefesector_seg` | `Jefesector_seg.Prueba` | Seguridad | Jefe de sector | 2 | general |
| `subjefe_seg` | `Subjefe_seg.Prueba` | Seguridad | Subjefe de perfil | 4 | general |
| `jefe_seg` | `Jefe_seg.Prueba` | Seguridad | Jefe de perfil | 4 | general |
| `tech2` | `Tech2.Prueba` | Tech | Empleado | 1 | critico |
| `subjefe_tech` | `Subjefe_tech.Prueba` | Tech | Subjefe de perfil | 2 | cientifico |
| `jefe_tech` | `Jefe_tech.Prueba` | Tech | Jefe de perfil | 3 | critico |
| `tech_bloqueado` | `Tech_bloqueado.Prueba` | Tech | Empleado (bloqueada) | 1 | general |
| `tech_desactivado` | `Tech_desactivado.Prueba` | Tech | Empleado (desactivada) | 1 | general |

## Hash de un usuario nuevo

Las contraseñas se guardan con Argon2id (RF-005), nunca en claro. Para añadir un usuario a `003_datos_prueba.sql`, genera el hash desde la raíz del proyecto y pégalo en `hash_contrasena`:

```
.venv/bin/python -c "from getpass import getpass; from argon2 import PasswordHasher; print(PasswordHasher().hash(getpass('Contraseña: ')))"
```

En Windows, `.venv\Scripts\python` en vez de `.venv/bin/python`. La contraseña se pide sin mostrarla, así no queda en el historial de la terminal. Cada vez sale un hash distinto porque lleva una sal aleatoria; es normal. Apunta la contraseña en la tabla de arriba.

## TLS

La app solo se conecta cifrado (RF-016): comprueba que el certificado del servidor lo firma nuestra autoridad propia (CA) y que es para `127.0.0.1`. Los usuarios de BD de la app tienen `REQUIRE SSL` (`db/008_tls.sql`), y el reset falla con un aviso si MariaDB no tiene TLS configurado. Hay que hacerlo una vez en cada equipo; el instalador lo hace solo. A mano:

1. Genera los certificados (quedan en `db/certificados/`, que no se sube). Necesita el `.venv` con `requirements.txt` instalado:

   ```
   ./db/generar_certificados.sh
   ```

2. Configura MariaDB con ellos y reinícialo.

   **Arch.** MariaDB se ejecuta como el usuario `mysql`, que no puede leer tu carpeta personal, así que se copian a `/etc/my.cnf.d/certificados/`. La configuración va en un archivo propio dentro de `/etc/my.cnf.d/` (es lo mismo que añadirla a `server.cnf`):

   ```
   sudo install -d -o mysql -g mysql -m 750 /etc/my.cnf.d/certificados
   sudo install -o mysql -g mysql -m 644 db/certificados/ca.pem db/certificados/servidor.pem /etc/my.cnf.d/certificados/
   sudo install -o mysql -g mysql -m 600 db/certificados/servidor-key.pem /etc/my.cnf.d/certificados/
   printf '[mariadb]\nssl_ca = /etc/my.cnf.d/certificados/ca.pem\nssl_cert = /etc/my.cnf.d/certificados/servidor.pem\nssl_key = /etc/my.cnf.d/certificados/servidor-key.pem\ntls_version = TLSv1.2,TLSv1.3\n' | sudo tee /etc/my.cnf.d/a3i-tls.cnf
   sudo systemctl restart mariadb
   ```

   **macOS (Homebrew).** MariaDB se ejecuta con tu usuario, pero macOS no deja al servicio leer Descargas, Documentos ni Escritorio. Por eso los certificados se copian a `<prefijo>/etc/my.cnf.d/certificados`, con la clave solo para su dueño (600). `<prefijo>` es lo que da `brew --prefix`: `/opt/homebrew`, o `/usr/local` en un Mac con Intel. La configuración va en `<prefijo>/etc/my.cnf.d/a3i-tls.cnf`. Si `my.cnf` no incluye esa carpeta, se le añade `!includedir <prefijo>/etc/my.cnf.d` y antes se copia a `my.cnf.bak`. Es lo que hace `instalar.sh`. A mano, desde la raíz del proyecto:

   ```
   etc="$(brew --prefix)/etc"
   destino="$etc/my.cnf.d/certificados"
   mkdir -p "$destino" && chmod 700 "$destino"
   cp db/certificados/ca.pem db/certificados/servidor.pem db/certificados/servidor-key.pem "$destino/"
   chmod 644 "$destino/ca.pem" "$destino/servidor.pem" && chmod 600 "$destino/servidor-key.pem"
   grep -q '^!includedir .*my\.cnf\.d' "$etc/my.cnf" || { cp "$etc/my.cnf" "$etc/my.cnf.bak"; printf '\n!includedir %s/my.cnf.d\n' "$etc" >> "$etc/my.cnf"; }
   printf '[mariadb]\nssl_ca = %s/ca.pem\nssl_cert = %s/servidor.pem\nssl_key = %s/servidor-key.pem\ntls_version = TLSv1.2,TLSv1.3\n' "$destino" "$destino" "$destino" > "$etc/my.cnf.d/a3i-tls.cnf"
   brew services restart mariadb
   ```

   **Windows.** Copia los certificados a una carpeta `certificados` junto a los datos de MariaDB, escribe allí `a3i-tls.cnf` con la sección `[mariadb]` de arriba (rutas con `/`), añade al final de `my.ini` la línea `!include <carpeta de datos>/a3i-tls.cnf` y reinicia con `net stop MariaDB` y `net start MariaDB`. Es lo que hace `instalar.bat`.

3. Comprueba que MariaDB ha cargado el certificado (debe salir la ruta de `servidor.pem`):

   ```
   mariadb -u root -p -e "SELECT @@ssl_cert, @@tls_version"
   ```

   Si entras sin contraseña por `unix_socket` (como en el Mac de Alejandro), quita `-u root -p` aquí y en el reset: root no necesita TLS por el socket, solo los usuarios de la app.

4. Añade al `.env` la línea `DB_SSL_CA=db/certificados/ca.pem` (está en `.env.example`), ejecuta el reset y las pruebas.
