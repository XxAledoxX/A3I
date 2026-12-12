# A3I

Dashboard de escritorio para una central nuclear (maqueta) con tres perfiles: Científicos, Seguridad y Tech.

Proyecto de Ingeniería I, Universidad Europea, curso 2026-2027.
Equipo: Alejandro Dotor, Arturo Fernández y Aarón Peñafiel.

## Ramas

- `main`: versión estable de cada sprint, con tag.
- `production`: solo recibe de `main`.
- `development`: de aquí salen las ramas de tarea (`AD/RF-004-login`, ...) y aquí vuelven por PR.

Cada rama de tarea lleva su archivo en `tareas/` con el nombre del alumno y la tarea (`tareas/ALEJANDRO_RF-022.txt`).

- Una rama por RF. Si una depende de otra, sale de ella, y su PR va contra esa rama.
- Al fusionar una rama que tiene otra encima, marcar «Delete branch»: GitHub pasa solo el PR siguiente a `development`.
- Para ponerse al día, merge de `origin/development`. Nada de rebase, `--amend`, `--fixup` ni `push --force`: los cambios van en commits nuevos.
- Cada commit deja la app funcionando y las pruebas pasando.
- Ningún PR se fusiona sin la revisión de otro compañero.

## Instalación

Sistemas: Arch, macOS (con Homebrew) y Windows. Desde la raíz del proyecto:

```
./instalar.sh        # Arch y Mac
instalar.bat         # Windows
```

Busca Python 3.14 y MariaDB y, si faltan, pregunta antes de instalarlos. Después crea el `.venv`, el `.env` con 5 contraseñas al azar y los certificados, configura TLS en MariaDB, hace el reset y lanza las pruebas. Al acabar dice cómo entrar a la BD y dónde está el `.env`.

- Si ya hay `.env` y certificados, se conservan; `--nuevo` los cambia todos.
- `--mostrar-claves` enseña las contraseñas de la app en el resumen.
- `--en-seco` solo enseña lo que haría.
- En Windows pide la contraseña de root de MariaDB y no la guarda.

Hay que repetirlo (o hacer el reset) después de cada `git pull` que cambie algo en `db/`.

## Arranque

Para arrancar la app y el simulador a la vez (al cerrar la app, se para el simulador; la salida del simulador queda en `logs/simulador.log`):

```
./iniciar.sh         # Arch y Mac
iniciar.bat          # Windows
```

Con `--sin-simulador` solo abre la app. Si ya hay un simulador en marcha, no lanza otro.

## Instalación a mano

Lo mismo que hace el instalador, paso a paso.

1. **Requisitos:** Python 3.14, MariaDB y `bash`.
2. **Entorno de Python**, desde la raíz del proyecto:
   ```
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
   En Windows: `.venv\Scripts\activate` en vez de `source .venv/bin/activate`.
3. **`.env`:** copia la plantilla y genera las 5 contraseñas con el bucle de [db/README.md](db/README.md).
   ```
   cp .env.example .env
   ```
4. **Certificados y TLS:** con el `.venv` hecho, genera los certificados y configura MariaDB con ellos, como explica el apartado [TLS de db/README.md](db/README.md#tls). Se hace una vez en cada equipo.
   ```
   ./db/generar_certificados.sh
   ```
5. **Base de datos:**
   ```
   ./db/reset_db.sh
   ```
   En Arch, con `sudo ./db/reset_db.sh`, porque root entra por `unix_socket`: cuando pida la contraseña, pulsa Enter.
6. **Pruebas:**
   ```
   ./tests/ejecutar_tests.sh
   ```
   El recorrido de punta a punta de RF-060 guarda cambios y va aparte, entre dos resets: `sudo ./db/reset_db.sh`, `A3I_E2E=1 python -m unittest -v tests.e2e_rf060` y otra vez `sudo ./db/reset_db.sh`.
7. **Arrancar la app:**
   ```
   python main.py
   ```
   Los usuarios de prueba y sus contraseñas están en [db/README.md](db/README.md#usuarios-de-prueba).
8. **Lecturas en directo:** en otra terminal, con el entorno activado:
   ```
   python simulador.py
   ```
   Si el simulador no está en marcha, los actuadores no se mueven.

## Pruebas

- Batería y recorrido de punta a punta: paso 6 de «Instalación a mano».
- Pruebas SQL de las restricciones: [Pruebas de restricciones en db/README.md](db/README.md#pruebas-de-restricciones).

## Documentación

En `Assets/Models/vigente/`:

- `Arquitectura-aplicacion-BD.pdf`: cómo se conecta la app a MariaDB (TLS, procedimientos, un usuario de BD por perfil).
- `Diseno-MVC.pdf`: capas y carpetas de la app.
- `Diagrama-ER.png`: diagrama entidad-relación.
- `Modelo-relacional.png`: tablas, columnas y restricciones de `a3i`, `a3i_lecturas` y `a3i_auditoria`.
- `Diccionario-dominios.pdf`: valores permitidos de cada dato.
- `Reglas-acceso.pdf`: qué ve y qué hace cada usuario.
- `Diseno-alertas.pdf`: alertas y alarmas.
- `Modelo-niveles-solicitudes.pdf`: quién pide, aprueba y usa un permiso.
- `Diseno-actuadores.pdf`: consignas y bandas de los actuadores.

[db/README.md](db/README.md): scripts, usuarios, pruebas SQL y TLS de la base de datos.
