#!/usr/bin/env bash
# Instala A3I (instalar.py) en Arch y Mac. Busca Python 3.14 y, si falta, lo instala preguntando
# Uso: ./instalar.sh [--en-seco] [--nuevo] [--mostrar-claves]
set -euo pipefail
raiz="$(cd "$(dirname "$0")" && pwd)"
if ! command -v python3.14 >/dev/null; then
    case "$(uname -s)" in
        Darwin) orden=(brew install python@3.14) ;;
        *) orden=(sudo pacman -S --needed python) ;;
    esac
    read -rp "Falta Python 3.14. ¿Lo instalo con «${orden[*]}»? [s/N] " respuesta
    if [[ "$respuesta" != [sS]* ]]; then
        echo "Sin Python 3.14 no se puede instalar." >&2
        exit 1
    fi
    "${orden[@]}"
fi
exec python3.14 "$raiz/instalar.py" "$@"
