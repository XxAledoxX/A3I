"""Exportación del histórico a CSV para abrirlo en Excel o LibreOffice."""

import csv
from pathlib import Path


def _numero(valor) -> str:
    # Excel en español espera coma decimal
    return f"{valor:.2f}".replace(".", ",")


def exportar_historico(ruta: Path | str, variable: str, unidad: str,
                       filas: list[dict]) -> None:
    """Guarda las filas de historico_lecturas. Separador ; y UTF-8 con BOM para Excel."""
    with open(ruta, "w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.writer(archivo, delimiter=";")
        if variable == "llama":
            escritor.writerow(["fecha_hora", "fuego", "lecturas"])
            for fila in filas:
                escritor.writerow([fila["fecha_hora"].strftime("%Y-%m-%d %H:%M:%S"),
                                   "Sí" if fila["valor_maximo"] else "No", fila["lecturas"]])
            return

        sufijo = f" ({unidad})" if unidad else ""
        escritor.writerow(["fecha_hora", f"media{sufijo}", f"minimo{sufijo}",
                           f"maximo{sufijo}", "lecturas"])
        for fila in filas:
            escritor.writerow([
                fila["fecha_hora"].strftime("%Y-%m-%d %H:%M:%S"),
                _numero(fila["valor_medio"]),
                _numero(fila["valor_minimo"]),
                _numero(fila["valor_maximo"]),
                fila["lecturas"],
            ])
