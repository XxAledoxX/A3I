"""Genera modelo-relacional.dot (modelo relacional del Sprint 4) y el PNG."""
import subprocess
from pathlib import Path

AQUI = Path(__file__).parent
SALIDA = AQUI / "Modelo-relacional.png"

COLOR = "#26b0aa"

# (clave, columna, tipo)
PERFIL = "ENUM('cientificos', 'seguridad', 'tech'), NOT NULL"
TABLAS = {
    "a3i": {
        "sector": [
            ("PK", "id_sector", "INT, AUTO_INCREMENT"),
            ("", "nombre", "VARCHAR(20), NOT NULL, UNIQUE"),
            ("", "nivel", "TINYINT, NOT NULL,<BR ALIGN='LEFT'/>CHECK (nivel BETWEEN 1 AND 4)"),
            ("", "perfil", PERFIL),
        ],
        "usuario": [
            ("PK", "id_usuario", "INT, AUTO_INCREMENT"),
            ("", "nombre", "VARCHAR(50), NOT NULL"),
            ("", "login", "VARCHAR(30), NOT NULL, UNIQUE"),
            ("", "hash_contrasena", "VARCHAR(255), NOT NULL"),
            ("", "intentos_fallidos", "TINYINT UNSIGNED, NOT NULL, DEFAULT 0"),
            ("", "estado", "ENUM('activo', 'bloqueado', 'desactivado'),<BR ALIGN='LEFT'/>NOT NULL, DEFAULT 'activo'"),
            ("", "rango", "ENUM('empleado', 'jefe_sector', 'subjefe_sector',<BR ALIGN='LEFT'/>'jefe_perfil', 'subjefe_perfil'), NOT NULL"),
            ("", "nivel", "TINYINT, NOT NULL, DEFAULT 1,<BR ALIGN='LEFT'/>CHECK (nivel BETWEEN 1 AND 4)"),
            ("", "perfil", PERFIL),
            ("FK", "id_sector", "INT, NOT NULL → sector(id_sector)"),
        ],
        "dispositivo": [
            ("PK", "id_dispositivo", "INT, AUTO_INCREMENT"),
            ("", "nombre", "VARCHAR(50), NOT NULL, UNIQUE"),
            ("", "estado", "ENUM('operativo', 'a_revisar', 'mantenimiento',<BR ALIGN='LEFT'/>'sin_conexion'), NOT NULL, DEFAULT 'operativo'"),
            ("", "visible_todos", "BOOLEAN, NOT NULL, DEFAULT FALSE"),
            ("FK", "id_sector", "INT, NOT NULL → sector(id_sector)"),
        ],
        "sensor": [
            ("PK, FK", "id_dispositivo", "INT → dispositivo(id_dispositivo)"),
            ("", "intervalo_segundos", "SMALLINT UNSIGNED, NOT NULL, DEFAULT 5"),
        ],
        "actuador": [
            ("PK, FK", "id_dispositivo", "INT → dispositivo(id_dispositivo)"),
            ("", "consigna", "TINYINT UNSIGNED, NOT NULL, DEFAULT 0"),
            ("", "posicion", "TINYINT UNSIGNED, NOT NULL, DEFAULT 0"),
            ("", "movimiento", "ENUM('inmovil', 'en_movimiento'),<BR ALIGN='LEFT'/>NOT NULL, DEFAULT 'inmovil'"),
            ("", "velocidad", "TINYINT UNSIGNED, NOT NULL, DEFAULT 25"),
            ("", "max_normal", "TINYINT UNSIGNED, NULL"),
            ("", "max_restringida", "TINYINT UNSIGNED, NULL"),
            ("", "fecha_consigna", "DATETIME, NULL"),
            ("FK", "id_usuario_consigna", "INT, NULL → usuario(id_usuario)"),
            ("CHECK", "", "consigna &lt;= 100 AND posicion &lt;= 100"),
            ("CHECK", "", "(max_normal IS NULL AND max_restringida IS NULL) OR<BR ALIGN='LEFT'/>(max_normal IS NOT NULL AND max_restringida IS NOT NULL AND<BR ALIGN='LEFT'/>max_normal &lt;= max_restringida AND max_restringida &lt;= 100)"),
            ("CHECK", "", "velocidad BETWEEN 1 AND 100"),
        ],
        "variable": [
            ("PK", "id_variable", "INT, AUTO_INCREMENT"),
            ("", "nombre", "VARCHAR(50), NOT NULL, UNIQUE"),
            ("", "unidad", "VARCHAR(10), NOT NULL"),
            ("", "minimo_normal", "DECIMAL(7,2), NULL"),
            ("", "maximo_normal", "DECIMAL(7,2), NULL"),
            ("FK", "id_sensor", "INT, NOT NULL → sensor(id_dispositivo)"),
            ("CHECK", "", "minimo_normal &lt; maximo_normal"),
        ],
        "solicitud": [
            ("PK", "id_solicitud", "INT, AUTO_INCREMENT"),
            ("", "tipo", "ENUM('cambio_equipo', 'mantenimiento', 'revision',<BR ALIGN='LEFT'/>'accion_restringida', 'alta_usuario', 'baja_usuario',<BR ALIGN='LEFT'/>'modificacion_usuario', 'cambio_nivel', 'acceso_sector'),<BR ALIGN='LEFT'/>NOT NULL"),
            ("", "prioridad", "ENUM('baja', 'normal', 'alta'), NOT NULL, DEFAULT 'normal'"),
            ("", "estado", "ENUM('pendiente', 'aceptada', 'rechazada', 'cancelada',<BR ALIGN='LEFT'/>'caducada'), NOT NULL, DEFAULT 'pendiente'"),
            ("", "fase", "ENUM('autorizada', 'ejecucion', 'cierre'), NULL"),
            ("", "motivo", "VARCHAR(255), NOT NULL"),
            ("FK", "id_solicitante", "INT, NOT NULL → usuario(id_usuario)"),
            ("FK", "id_ejecutor", "INT, NULL → usuario(id_usuario)"),
            ("FK", "id_sector", "INT, NOT NULL → sector(id_sector)"),
            ("FK", "id_alerta", "INT, NULL → alerta(id_alerta)"),
            ("", "duracion_min", "SMALLINT UNSIGNED, NOT NULL"),
            ("", "fecha_creacion", "DATETIME, NOT NULL, DEFAULT CURRENT_TIMESTAMP"),
            ("", "fecha_resolucion", "DATETIME, NULL"),
            ("", "fecha_caducidad", "DATETIME, NULL"),
            ("", "fecha_inicio", "DATETIME, NULL"),
            ("", "fecha_cierre", "DATETIME, NULL"),
            ("", "justificacion_cierre", "TEXT, NULL"),
            ("CHECK", "", "duracion_min &gt; 0"),
            ("CHECK", "", "(estado = 'aceptada') = (fase IS NOT NULL)"),
        ],
        "objetivo_solicitud": [
            ("PK", "id_objetivo", "INT, AUTO_INCREMENT"),
            ("FK", "id_solicitud", "INT, NOT NULL → solicitud(id_solicitud)"),
            ("FK", "id_dispositivo", "INT, NULL → dispositivo(id_dispositivo)"),
            ("FK", "id_usuario", "INT, NULL → usuario(id_usuario)"),
            ("", "fecha_uso", "DATETIME, NULL"),
            ("", "consigna", "TINYINT UNSIGNED, NULL"),
            ("", "fecha_orden", "DATETIME, NULL"),
            ("UQ", "", "(id_solicitud)"),
            ("UQ", "", "(id_solicitud, id_dispositivo)"),
            ("UQ", "", "(id_solicitud, id_usuario)"),
            ("CHECK", "", "(id_dispositivo IS NULL) &lt;&gt; (id_usuario IS NULL)"),
            ("CHECK", "", "consigna IS NULL OR<BR ALIGN='LEFT'/>(consigna &lt;= 100 AND id_dispositivo IS NOT NULL)"),
            ("CHECK", "", "fecha_orden IS NULL OR consigna IS NOT NULL"),
        ],
        "aprobacion": [
            ("PK, FK", "id_solicitud", "INT → solicitud(id_solicitud)"),
            ("PK, FK", "id_usuario", "INT → usuario(id_usuario)"),
            ("", "decision", "ENUM('aceptada', 'rechazada'), NOT NULL"),
            ("", "comentario", "VARCHAR(255), NULL"),
            ("", "fecha", "DATETIME, NOT NULL, DEFAULT CURRENT_TIMESTAMP"),
        ],
        "parametro": [
            ("PK", "nombre", "VARCHAR(40)"),
            ("", "valor", "INT, NOT NULL"),
        ],
        "alerta": [
            ("PK", "id_alerta", "INT, AUTO_INCREMENT"),
            ("FK", "id_variable", "INT, NOT NULL → variable(id_variable)"),
            ("", "tipo", "ENUM('aviso', 'alarma'), NOT NULL"),
            ("", "estado", "ENUM('pendiente', 'en_curso', 'por_revisar',<BR ALIGN='LEFT'/>'resuelta'), NOT NULL, DEFAULT 'pendiente'"),
            ("", "id_lectura", "BIGINT, NOT NULL (sin FK)"),
            ("", "id_lectura_alarma", "BIGINT, NULL (sin FK)"),
            ("FK", "id_encargado", "INT, NULL → usuario(id_usuario)"),
            ("FK", "id_asignador", "INT, NULL → usuario(id_usuario)"),
            ("", "fecha_asignacion", "DATETIME, NULL"),
            ("", "fecha_terminada", "DATETIME, NULL"),
            ("", "motivo_devolucion", "VARCHAR(255), NULL"),
            ("FK", "id_revisor", "INT, NULL → usuario(id_usuario)"),
            ("", "fecha_resolucion", "DATETIME, NULL"),
            ("IDX", "(id_variable, estado)", "índice para la alerta activa de una variable"),
        ],
        "notificacion": [
            ("PK", "id_notificacion", "INT, AUTO_INCREMENT"),
            ("FK", "id_destinatario", "INT, NOT NULL → usuario(id_usuario)"),
            ("", "tipo", "ENUM('bloqueo_cuenta'), NOT NULL"),
            ("FK", "id_usuario_afectado", "INT, NOT NULL → usuario(id_usuario)"),
            ("", "fecha", "DATETIME, NOT NULL, DEFAULT CURRENT_TIMESTAMP"),
            ("", "leida", "BOOLEAN, NOT NULL, DEFAULT FALSE"),
            ("IDX", "(id_destinatario, leida)", "índice para los avisos sin leer"),
        ],
    },
    "a3i_lecturas": {
        "lectura": [
            ("PK", "id_lectura", "BIGINT, AUTO_INCREMENT"),
            ("FK", "id_variable", "INT, NOT NULL → a3i.variable(id_variable)"),
            ("", "valor", "DECIMAL(7,2), NOT NULL"),
            ("", "fecha_hora", "DATETIME, NOT NULL, DEFAULT CURRENT_TIMESTAMP"),
            ("IDX", "(id_variable, fecha_hora)", "índice para la última lectura y los rangos"),
        ],
    },
    "a3i_auditoria": {
        "registro": [
            ("PK", "id_registro", "BIGINT UNSIGNED, AUTO_INCREMENT"),
            ("", "fecha", "DATETIME(3), NOT NULL,<BR ALIGN='LEFT'/>DEFAULT CURRENT_TIMESTAMP(3)"),
            ("", "id_usuario", "INT, NULL (sin FK)"),
            ("", "login", "VARCHAR(30), NULL"),
            ("", "perfil", "ENUM('cientificos', 'seguridad', 'tech'), NULL"),
            ("", "accion", "VARCHAR(40), NOT NULL"),
            ("", "objeto", "VARCHAR(30), NULL"),
            ("", "id_objeto", "INT, NULL"),
            ("", "detalle", "VARCHAR(500), NULL"),
            ("CHECK", "", "accion &lt;&gt; ''"),
            ("CHECK", "", "id_objeto IS NULL OR objeto IS NOT NULL"),
            ("IDX", "(fecha)", "índice por fecha"),
            ("IDX", "(id_usuario, fecha)", "índice por usuario y fecha"),
        ],
    },
}

# (tabla, columna FK, tabla destino, columna PK)
RELACIONES = [
    ("usuario", "id_sector", "sector", "id_sector"),
    ("dispositivo", "id_sector", "sector", "id_sector"),
    ("sensor", "id_dispositivo", "dispositivo", "id_dispositivo"),
    ("actuador", "id_dispositivo", "dispositivo", "id_dispositivo"),
    ("actuador", "id_usuario_consigna", "usuario", "id_usuario"),
    ("variable", "id_sensor", "sensor", "id_dispositivo"),
    ("lectura", "id_variable", "variable", "id_variable"),
    ("solicitud", "id_solicitante", "usuario", "id_usuario"),
    ("solicitud", "id_ejecutor", "usuario", "id_usuario"),
    ("solicitud", "id_sector", "sector", "id_sector"),
    ("solicitud", "id_alerta", "alerta", "id_alerta"),
    ("objetivo_solicitud", "id_solicitud", "solicitud", "id_solicitud"),
    ("objetivo_solicitud", "id_dispositivo", "dispositivo", "id_dispositivo"),
    ("objetivo_solicitud", "id_usuario", "usuario", "id_usuario"),
    ("aprobacion", "id_solicitud", "solicitud", "id_solicitud"),
    ("aprobacion", "id_usuario", "usuario", "id_usuario"),
    ("alerta", "id_variable", "variable", "id_variable"),
    ("alerta", "id_encargado", "usuario", "id_usuario"),
    ("alerta", "id_asignador", "usuario", "id_usuario"),
    ("alerta", "id_revisor", "usuario", "id_usuario"),
    ("notificacion", "id_destinatario", "usuario", "id_usuario"),
    ("notificacion", "id_usuario_afectado", "usuario", "id_usuario"),
]

# Relaciones 1:1: un dispositivo tiene como mucho un sensor/actuador y una solicitud, un objetivo
UNO_A_UNO = {("sensor", "id_dispositivo"), ("actuador", "id_dispositivo"),
             ("objetivo_solicitud", "id_solicitud")}

# FK que admiten NULL: en el lado de la tabla referenciada, cero o uno
OPCIONALES = {
    ("solicitud", "id_ejecutor"), ("solicitud", "id_alerta"),
    ("objetivo_solicitud", "id_dispositivo"), ("objetivo_solicitud", "id_usuario"),
    ("alerta", "id_encargado"), ("alerta", "id_asignador"), ("alerta", "id_revisor"),
    ("actuador", "id_usuario_consigna"),
}

# Referencias sin FK: (tabla, columna, tabla destino, columna PK)
SIN_FK = [
    ("alerta", "id_lectura", "lectura", "id_lectura"),
    ("alerta", "id_lectura_alarma", "lectura", "id_lectura"),
    ("registro", "id_usuario", "usuario", "id_usuario"),
]


def tabla_html(nombre, columnas):
    celda = 'BORDER="1" COLOR="{c}" ALIGN="LEFT" BALIGN="LEFT" CELLPADDING="7"'.format(c=COLOR)
    filas = [
        f'<TR><TD COLSPAN="3" BGCOLOR="{COLOR}" CELLPADDING="9" BORDER="1" COLOR="{COLOR}">'
        f'<FONT COLOR="white" POINT-SIZE="17">{nombre}</FONT></TD></TR>'
    ]
    for clave, col, tipo in columnas:
        estilo = "<I>{}</I>" if clave in ("IDX", "CHECK", "UQ") else "{}"
        puerto = col or f"check{len(filas)}"
        filas.append(
            f'<TR><TD {celda} WIDTH="60" PORT="{puerto}_k">{clave}</TD>'
            f'<TD {celda} PORT="{puerto}">{estilo.format(col) if col else ""}</TD>'
            f'<TD {celda} PORT="{puerto}_t">{estilo.format(tipo)}</TD></TR>'
        )
    return ('<<TABLE BORDER="2" COLOR="{c}" CELLBORDER="0" CELLSPACING="0">'.format(c=COLOR)
            + "".join(filas) + "</TABLE>>")


def generar():
    lineas = [
        "// Generado por modelo-relacional.py",
        "digraph relacional {",
        '  graph [rankdir=LR, bgcolor=white, fontname="DejaVu Sans", pad=0.4,'
        ' nodesep=0.5, ranksep=1.1, splines=spline];',
        '  node [shape=plaintext, fontname="DejaVu Sans", fontsize=14];',
        '  edge [color="#888888", penwidth=2, dir=both, arrowsize=1.2];',
    ]
    for bd, tablas in TABLAS.items():
        lineas.append(f"  subgraph cluster_{bd} {{")
        lineas.append(f'    label=<<B>{bd}</B>>; labeljust=l; fontsize=20; fontcolor="#555555";'
                      ' style="dashed,rounded"; color="#777777"; penwidth=1.5;')
        for nombre, columnas in tablas.items():
            lineas.append(f"    {nombre} [label={tabla_html(nombre, columnas)}];")
        lineas.append("  }")
    for origen, fk, destino, pk in RELACIONES:
        cola = "teeodot" if (origen, fk) in UNO_A_UNO else "crowodot"
        extremo = "teeodot" if (origen, fk) in OPCIONALES else "teetee"
        # La tabla referenciada queda a la izquierda y la que tiene la FK a la derecha
        lineas.append(f"  {destino}:{pk}_t:e -> {origen}:{fk}_k:w "
                      f"[arrowtail={extremo}, arrowhead={cola}];")
    for origen, col, destino, pk in SIN_FK:
        lineas.append(f"  {destino}:{pk}_t:e -> {origen}:{col}_k:w "
                      f'[dir=none, style=dashed, label="sin FK", fontname="DejaVu Sans",'
                      f' fontsize=13, fontcolor="#555555"];')
    lineas.append("}")
    dot = AQUI / "modelo-relacional.dot"
    dot.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return dot


if __name__ == "__main__":
    import sys
    dot = generar()
    salida = Path(sys.argv[1]) if len(sys.argv) > 1 else SALIDA
    dpi = sys.argv[2] if len(sys.argv) > 2 else "200"
    subprocess.run(["dot", "-Tpng", f"-Gdpi={dpi}", str(dot), "-o", str(salida)], check=True)
    print(salida.resolve())
