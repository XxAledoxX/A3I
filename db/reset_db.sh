#!/usr/bin/env bash
# Borra las BD a3i, a3i_lecturas y a3i_auditoria y las vuelve a crear (db/reset.py)
# Uso: ./db/reset_db.sh (pide la contraseña de root)
raiz="$(cd "$(dirname "$0")/.." && pwd)"
python="$raiz/.venv/bin/python"; [[ -x "$python" ]] || python=python3.14
exec "$python" "$raiz/db/reset.py" "$@"
