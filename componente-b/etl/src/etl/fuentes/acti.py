"""Encuesta Nacional de Actividades de Ciencia, Tecnología e Innovación (ACTI) 2012–2014.

INEC y SENESCYT, publicada en 2015 (CC BY 4.0, tabulados oficiales). Es la única ronda con
tabulados abiertos y no está en el catálogo nacional: se descarga del sitio del INEC. Se leen los
tabulados tal como se publican, sin recalcular:
- gasto nacional en ACTI y su relación con el PIB (tabulados ACTI);
- gasto empresarial en I+D, actividades de innovación (incluidas la adquisición de software y de
  hardware) y apoyo público no reembolsable (tabulados de innovación).

En las tablas por sector y tamaño, el INEC expresa cada celda como porcentaje del total de
empresas investigadas (las filas suman el total), no dentro de cada sector: no son tasas
sectoriales.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from pathlib import Path

# Archivo → (clave, ruta dentro del ZIP). La numeración de archivos no siempre coincide con la de
# las tablas y hay nombres repetidos en subcarpetas, por eso se fija la ruta completa.
TABLES = {
    "tabulados_acti_2015_csv.zip": {
        "gasto_acti": "Tabulados ACTI_2015 CSV/ACTI_ 1.csv",
        "gasto_acti_pib": "Tabulados ACTI_2015 CSV/ACTI_2.csv",
    },
    "tabulados_innovacion_2015_csv.zip": {
        "gasto_id_empresas": "Tabulados INN_2015 CSV/Tabulados INN_2015_1/INN_ 1.csv",
        "actividades_de_innovacion": "Tabulados INN_2015 CSV/Tabulados INN_2015_1/INN_7.csv",
        "apoyo_publico": "Tabulados INN_2015 CSV/Tabulados INN_2015_1/INN_10.csv",
        "tipo_de_innovacion": "Tabulados INN_2015 CSV/Tabulados INN_2015_2/INN_37.csv",
        "innovadoras_producto_o_proceso": "Tabulados INN_2015 CSV/Tabulados INN_2015_2/INN_39.csv",
    },
}


def _value(text: str) -> float | str:
    """'16.69%' → 0.1669; '1,386.66' → 1386.66; el resto queda como texto."""
    cell = text.strip()
    number = cell.rstrip("%").replace(",", "")
    if re.fullmatch(r"-?\d+(\.\d+)?", number):
        value = float(number)
        return round(value / 100, 6) if cell.endswith("%") else value
    return cell


def parse_tables(text: str) -> list[dict]:
    """Tablas de un tabulado: título, encabezado y filas, separadas por las filas «TABLA …»."""
    tables: list[dict] = []
    for raw in csv.reader(io.StringIO(text)):
        row = [c.strip() for c in raw]
        while row and not row[-1]:
            row.pop()
        if not row or row[0].startswith(("Elaborado", "ÍNDICE")):
            continue
        first = row[0]
        if first.upper().startswith("TABLA"):
            title = re.sub(r"\s+", " ", first)
            tables.append({"titulo": title, "encabezado": None, "filas": []})
        elif first.startswith(("Fuente", "*", "Nota")):
            if tables:
                tables[-1].setdefault("notas", []).append(re.sub(r"\s+", " ", first))
        elif tables and tables[-1]["encabezado"] is None:
            tables[-1]["encabezado"] = [c for c in row if c]
        elif tables:
            values = [_value(c) for c in row[1:] if c]
            tables[-1]["filas"].append({"categoria": first, "valores": values})
    return tables


def read(folder: Path) -> dict:
    """Tablas seleccionadas de los tabulados ACTI e innovación, por archivo."""
    result = {}
    for archive, members in TABLES.items():
        with zipfile.ZipFile(folder / archive) as z:
            for key, member in members.items():
                result[key] = parse_tables(z.read(member).decode("latin-1"))
    return result
