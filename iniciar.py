"""Arranque de A3I (RF-023): el simulador en segundo plano y la app.

Lo lanzan iniciar.sh (Arch y Mac) e iniciar.bat (Windows). Comprueba el .env y que MariaDB
está en marcha; lanza el simulador con su salida en logs/simulador.log (si no hay ya uno),
abre la app y, al cerrarla, para el simulador que ha lanzado.

    python iniciar.py [--sin-simulador]
"""

import argparse
import re
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "db"))
import reset  # noqa: E402  (db/reset.py, para leer el .env)

ENV = RAIZ / ".env"
LOGS = RAIZ / "logs"
LOG_SIMULADOR = LOGS / "simulador.log"
SEGUNDOS_ARRANQUE = 1
SEGUNDOS_PARADA = 5

# Cómo poner en marcha MariaDB en cada sistema
ARRANCAR_MARIADB = {
    "win32": "net start MariaDB (en una consola de administrador)",
    "darwin": "brew services start mariadb",
    "linux": "sudo systemctl start mariadb",
}


class ErrorInicio(Exception):
    pass


def python_venv() -> Path:
    if sys.platform == "win32":
        return RAIZ / ".venv" / "Scripts" / "python.exe"
    return RAIZ / ".venv" / "bin" / "python"


def comprobar_instalacion() -> None:
    if not ENV.is_file() or not python_venv().exists():
        lanzador = "instalar.bat" if sys.platform == "win32" else "./instalar.sh"
        raise ErrorInicio(f"Falta la instalación (.env o .venv): lanza antes {lanzador}")


def mariadb_en_marcha(host: str, puerto: int) -> bool:
    try:
        with socket.create_connection((host, puerto), timeout=2):
            return True
    except OSError:
        return False


def comprobar_mariadb() -> None:
    env = reset.leer_env(ENV)
    host, puerto = env.get("DB_HOST", "127.0.0.1"), int(env.get("DB_PORT", "3306"))
    if not mariadb_en_marcha(host, puerto):
        sistema = "linux" if sys.platform.startswith("linux") else sys.platform
        raise ErrorInicio(f"MariaDB no responde en {host}:{puerto}. "
                          f"Ponla en marcha con: {ARRANCAR_MARIADB.get(sistema, '')}")


def es_simulador(programa: str, linea: str) -> bool:
    """Un Python que ejecuta simulador.py, esté donde esté (también con espacios)."""
    nombre = re.split(r"[\\/]", programa.strip())[-1].lower()
    return nombre.startswith("python") and re.search(r"simulador\.py(\s|\"|$)", linea) is not None


def simulador_en_marcha() -> bool:
    """Si ya hay un simulador, lanzado por iniciar o a mano."""
    if sys.platform == "win32":
        # Solo procesos de Python: la línea de este powershell también lleva «simulador.py»
        orden = ["powershell", "-NoProfile", "-Command",
                 "@(Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' "
                 "-and $_.CommandLine -like '*simulador.py*' }).Count"]
        salida = subprocess.run(orden, capture_output=True, text=True).stdout.strip()
        return salida.isdigit() and int(salida) > 0
    # Candidatos: cualquier proceso que nombre simulador.py; luego se mira que sea Python,
    # así no cuenta un editor o un shell que lo nombre
    candidatos = subprocess.run(["pgrep", "-f", r"simulador\.py"], capture_output=True,
                                text=True).stdout.split()
    for pid in candidatos:
        programa = _ps(pid, "comm=")
        if programa and es_simulador(programa, _ps(pid, "args=")):
            return True
    return False


def _ps(pid: str, campo: str) -> str:
    return subprocess.run(["ps", "-o", campo, "-p", pid], capture_output=True,
                          text=True).stdout.strip()


def lanzar_simulador() -> subprocess.Popen:
    LOGS.mkdir(exist_ok=True)
    log = LOG_SIMULADOR.open("a", encoding="utf-8")
    log.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n")
    log.flush()
    opciones = {}
    if sys.platform == "win32":
        opciones["creationflags"] = subprocess.CREATE_NO_WINDOW
    proceso = subprocess.Popen([str(python_venv()), str(RAIZ / "simulador.py")], cwd=RAIZ,
                               stdout=log, stderr=subprocess.STDOUT,
                               stdin=subprocess.DEVNULL, **opciones)
    # El proceso ya tiene su copia del archivo
    log.close()
    return proceso


def parar(proceso: subprocess.Popen) -> None:
    if proceso.poll() is not None:
        return
    proceso.terminate()
    try:
        proceso.wait(SEGUNDOS_PARADA)
    except subprocess.TimeoutExpired:
        proceso.kill()
        proceso.wait()


def iniciar(sin_simulador: bool = False) -> int:
    comprobar_instalacion()
    comprobar_mariadb()

    simulador = None
    if sin_simulador:
        print("Sin simulador (--sin-simulador)")
    elif simulador_en_marcha():
        print("Ya hay un simulador en marcha: no se lanza otro")
    else:
        simulador = lanzar_simulador()
        try:
            simulador.wait(SEGUNDOS_ARRANQUE)
            print(f"El simulador se ha parado nada más arrancar: mira {LOG_SIMULADOR}")
            simulador = None
        except subprocess.TimeoutExpired:
            print(f"Simulador en marcha, con su salida en {LOG_SIMULADOR}")

    try:
        return subprocess.run([str(python_venv()), str(RAIZ / "main.py")], cwd=RAIZ).returncode
    finally:
        # También si la app falla o se corta con Ctrl+C
        if simulador is not None:
            parar(simulador)
            print("Simulador parado")


def main(argumentos: list[str] | None = None) -> int:
    lector = argparse.ArgumentParser(description="Arranca A3I y el simulador.")
    lector.add_argument("--sin-simulador", action="store_true",
                        help="abre la app sin lanzar el simulador")
    opciones = lector.parse_args(argumentos)
    try:
        return iniciar(opciones.sin_simulador)
    except ErrorInicio as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 1


if __name__ == "__main__":
    sys.exit(main())
