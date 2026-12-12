"""Borra las BD a3i, a3i_lecturas y a3i_auditoria y las vuelve a crear con los scripts de db/.

Lo usan db/reset_db.sh y instalar.py. Solo usa la librería estándar, para que funcione
también sin el .venv. Uso: python db/reset.py (pide la contraseña de root)
"""

import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# Clave del .env → variable de sesión que leen los scripts al crear los usuarios de BD
CLAVES = {
    "DB_PASSWORD_LOGIN": "a3i_login_password",
    "DB_PASSWORD_CIENTIFICOS": "a3i_cientificos_password",
    "DB_PASSWORD_SEGURIDAD": "a3i_seguridad_password",
    "DB_PASSWORD_TECH": "a3i_tech_password",
    "DB_SIMULADOR_PASSWORD": "a3i_simulador_password",
}
PATRON_CLAVE = re.compile(r"[A-Za-z0-9._-]{12,}")
COMANDO_ROOT = ["mariadb", "-u", "root", "-p"]

MENSAJE_SIN_ENV = "Falta el .env: copia .env.example a .env y rellena las contraseñas."


class ErrorReset(Exception):
    pass


def leer_env(ruta: Path) -> dict[str, str]:
    return leer_env_texto(ruta.read_text(encoding="utf-8"))


def leer_env_texto(texto: str) -> dict[str, str]:
    """Clave=valor de cada línea; si una clave se repite, vale la última."""
    valores = {}
    for linea in texto.splitlines():
        clave, igual, valor = linea.partition("=")
        if igual and not clave.lstrip().startswith("#"):
            valores[clave.strip()] = valor.strip("\r")
    return valores


def claves_validas(env: dict[str, str]) -> dict[str, str]:
    """Las 5 contraseñas, comprobadas; si alguna no vale, ErrorReset."""
    for clave in CLAVES:
        if not PATRON_CLAVE.fullmatch(env.get(clave, "")):
            raise ErrorReset(f"{clave} debe tener al menos 12 caracteres: "
                             "letras, números, '.', '_' o '-'.")
    return {clave: env[clave] for clave in CLAVES}


def scripts(carpeta: Path = RAIZ / "db") -> list[Path]:
    return sorted(carpeta.glob("[0-9][0-9][0-9]_*.sql"))


def sql_reset(claves: dict[str, str], archivos: list[Path]) -> bytes:
    lineas = [f"SET @{CLAVES[clave]} = '{valor}';\n" for clave, valor in claves.items()]
    # Primero a3i_lecturas: su FK a a3i.variable impide borrar a3i
    lineas.append("DROP DATABASE IF EXISTS a3i_lecturas;\n")
    return "".join(lineas).encode() + b"".join(archivo.read_bytes() for archivo in archivos)


def resetear(comando: list[str] = COMANDO_ROOT, raiz: Path = RAIZ) -> int:
    """Lanza el reset con el cliente de root dado y devuelve su código de salida."""
    env = raiz / ".env"
    if not env.is_file():
        raise ErrorReset(MENSAJE_SIN_ENV)
    sql = sql_reset(claves_validas(leer_env(env)), scripts(raiz / "db"))
    # Las contraseñas van por la entrada estándar para que no salgan en ps
    return subprocess.run(comando, input=sql).returncode


def main() -> int:
    try:
        return resetear()
    except ErrorReset as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
