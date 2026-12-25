"""Módulo TIC de la Encuesta Estructural Empresarial (ENESEM) 2024 del INEC.

Publica los cuadros oficiales tabulados (por sector económico y por tamaño de empresa) en
formato largo y valida la lectura reproduciendo el cuadro 1-A desde los microdatos con su
factor de expansión. Son estadísticas agregadas: no se asignan a empresas individuales."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from etl import config

EDITION = 2024
SOURCE_URL = (
    "https://www.ecuadorencifras.gob.ec/documentos/web-inec/Estadisticas_Economicas/"
    "Encuesta_Estructural_Empresarial/2024/2024_ENESEM_Modulo_de_TIC.zip"
)
LICENSE = "CC-BY-4.0"
TABLES_DIR = "2024_ENESEM_TIC_Tabulados_csv/"
MICRODATA = "2024_ENESEM_BDD_CSV_TIC/INEC_Encuesta Estructural Empresarial_TIC_2024.csv"


def _number(text: str) -> float | None:
    text = (text or "").strip()
    if not text or text in {"-", "—"}:
        return None
    try:
        return float(text.replace(".", "").replace(",", "."))
    except ValueError:
        return None


def _rows(raw: bytes) -> list[list[str]]:
    text = raw.decode("utf-8-sig", errors="replace")
    return list(csv.reader(io.StringIO(text), delimiter=";"))


def parse_table(raw: bytes, table: str, title: str) -> list[dict]:
    """Un cuadro oficial en formato largo: una fila por categoría e indicador.

    Los encabezados tienen dos niveles: el grupo (se arrastra hacia la derecha) y el detalle
    («Total», una opción o «%»). Un «%» toma el nombre de la columna anterior."""
    rows = _rows(raw)
    header = next(i for i, r in enumerate(rows) if len(r) > 1 and r[1].startswith("Código"))
    # Los encabezados tienen dos o tres niveles; el último contiene «%» en las columnas de
    # proporción. Cada nivel se arrastra hacia la derecha y la etiqueta es la más específica.
    last = next(
        (i for i in range(header + 1, header + 4) if "%" in [c.strip() for c in rows[i]]),
        header + 1,
    )
    levels = rows[header : last + 1]
    dimension = "tamano" if "tama" in rows[header][2].lower() else "sector"
    labels: dict[int, tuple[str, str]] = {}
    carried = [""] * len(levels)
    previous = ""
    width = max(len(r) for r in levels)
    for column in range(3, width):
        cells = [r[column].strip() if column < len(r) else "" for r in levels]
        for depth, cell in enumerate(cells[:-1]):
            if cell:
                carried[depth] = cell
                carried[depth + 1 :] = [""] * (len(carried) - depth - 1)
        if cells[-1] == "%":
            if previous:
                labels[column] = (previous + " (%)", "proporcion")
            continue
        specific = [
            c for c in [*carried[:-1], cells[-1]] if c and not c.lower().startswith("total")
        ]
        label = specific[-1] if specific else carried[0]
        if not label:
            continue
        low = label.lower()
        unit = "usd" if ("valor" in low or "gasto" in low or "monto" in low) else "numero"
        labels[column] = (label, unit)
        previous = label
    records = []
    for row in rows[last + 1 :]:
        if len(row) < 3 or not (row[1].strip() or row[2].strip()):
            if records:
                break
            continue
        category = row[2].strip()
        for column, (label, unit) in labels.items():
            value = _number(row[column]) if column < len(row) else None
            if value is not None:
                records.append(
                    {
                        "cuadro": table,
                        "titulo": title,
                        "dimension": dimension,
                        "codigo": row[1].strip() or None,
                        "categoria": category,
                        "indicador": label,
                        "unidad": unit,
                        "valor": value,
                    }
                )
    return records


def reproduce_investment(raw: bytes) -> dict[str, dict[str, float]]:
    """Cuadro 1-A desde los microdatos: empresas y empresas con inversión en TIC por sector."""
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig", errors="replace")), delimiter=";")
    totals: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"empresas": Decimal(0), "con_inversion": Decimal(0)}
    )
    seen = set()
    for row in rows:
        company, weight = row["id_empresa"], Decimal(row["f_exp"].replace(",", "."))
        if not company or company in seen or weight <= 0:
            raise ValueError("Identidad o factor de expansión inválido")
        seen.add(company)
        for group in ("Total Nacional", row["cod_sector"]):
            totals[group]["empresas"] += weight
            if row["tic1_1"].strip() == "1":
                totals[group]["con_inversion"] += weight
    return {k: {n: float(v) for n, v in values.items()} for k, values in totals.items()}


def process_tic(zip_path: Path | None = None, destino: Path | None = None) -> dict:
    zip_path = zip_path or (
        config.DATOS / "crudo/inec/enesem/tic_2024/2024_ENESEM_Modulo_de_TIC.zip"
    )
    destino = destino or config.DATOS / "plata/historico/inec/enesem_tic"
    body = zip_path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        index = _rows(archive.read(TABLES_DIR + "Índice.csv"))
        titles = {
            r[1].replace("Cuadro No.", "").strip(): r[2].strip()
            for r in index
            if len(r) > 2 and r[1].startswith("Cuadro")
        }
        records = []
        for table, title in sorted(titles.items()):
            records += parse_table(archive.read(f"{TABLES_DIR}C{table}.csv"), table, title)
        reproduced = reproduce_investment(archive.read(MICRODATA))
    published = {
        (r["codigo"] or "Total Nacional"): r["valor"]
        for r in records
        if r["cuadro"] == "1A" and r["indicador"] == "Con inversión en TIC"
    }
    differences = {
        group: abs(reproduced[group]["con_inversion"] - value) / value
        for group, value in published.items()
        if group in reproduced and value
    }
    if not differences or max(differences.values()) > 0.001:
        raise ValueError(f"El cuadro 1-A no se reproduce desde los microdatos: {differences}")
    result = {
        "edicion": EDITION,
        "fuente": "INEC, Encuesta Estructural Empresarial (ENESEM), módulo TIC",
        "url": SOURCE_URL,
        "licencia": LICENSE,
        "sha256": hashlib.sha256(body).hexdigest(),
        "granularidad": "agregado por sector económico o tamaño de empresa; no por empresa",
        "validacion": {
            "cuadro": "1A",
            "diferencia_relativa_maxima": max(differences.values()),
            "grupos": len(differences),
        },
        "cuadros": {k: v for k, v in sorted(titles.items())},
        "registros": records,
    }
    destino.mkdir(parents=True, exist_ok=True)
    target = destino / f"{EDITION}.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(target)
    return {k: v for k, v in result.items() if k != "registros"} | {
        "registros": len(records),
        "destino": str(target),
    }
