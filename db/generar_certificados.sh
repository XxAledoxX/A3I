#!/usr/bin/env bash
# Genera la CA y el certificado del servidor MariaDB para TLS (db/certificados.py)
# Uso: ./db/generar_certificados.sh; los deja en db/certificados/, que no se sube
raiz="$(cd "$(dirname "$0")/.." && pwd)"
python="$raiz/.venv/bin/python"; [[ -x "$python" ]] || python=python3.14
exec "$python" "$raiz/db/certificados.py" "$@"
