#!/usr/bin/env bash
# Arranca A3I y el simulador (iniciar.py) en Arch y Mac
# Uso: ./iniciar.sh [--sin-simulador]
raiz="$(cd "$(dirname "$0")" && pwd)"
python="$raiz/.venv/bin/python"; [[ -x "$python" ]] || python=python3.14
if ! command -v "$python" >/dev/null; then
    echo "Falta Python 3.14: lanza antes ./instalar.sh" >&2
    exit 1
fi
exec "$python" "$raiz/iniciar.py" "$@"
