"""PIB nominal anual, separado de los componentes y versiones financieras de Gold."""

import csv
import hashlib
import json
from decimal import Decimal
from pathlib import Path

from python_calamine import CalamineWorkbook
from sqlalchemy import text

from etl.bd.connection import require_local_postgres


def read_series(folder: Path, name: str, sheet: str, index: str, unit: str):
    path = folder / f"{name}.xlsx"
    book = CalamineWorkbook.from_path(str(path))
    labels = book.get_sheet_by_name(index).to_python()
    if not any(unit.lower() in str(row).lower() for row in labels):
        raise ValueError(f"Unidad sin verificar en {name}")
    header, *rows = book.get_sheet_by_name(sheet).to_python()
    column = header.index("PIB")
    values = {}
    for row in rows:
        key = str(row[0]).removesuffix(".0").strip()
        if not key.startswith(tuple(map(str, range(2012, 2026)))):
            continue
        if key in values:
            raise ValueError(f"Periodo duplicado en {name}: {key}")
        values[key] = Decimal(str(row[column])).quantize(Decimal("0.000001"))
    return values, {
        "archivo": path.name,
        "hoja": sheet,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def annual_total(demand, supply):
    periods = ["2025.I", "2025.II", "2025.III", "2025.IV"]
    for period in periods:
        if period not in demand or demand[period] != supply.get(period) or demand[period] <= 0:
            raise ValueError(f"PIB trimestral sin conciliar: {period}")
    return (sum(demand[p] for p in periods) / 1000).quantize(Decimal("0.000000001"))


def annual_rows(folder: Path):
    annual, source = read_series(
        folder,
        "retropolacion_1965_2024p",
        "Retro PIB nominal",
        "Indice",
        "Producto Interno Bruto (millones de USD)",
    )
    unit = "Miles de USD, Datos Brutos"
    demand, tou = read_series(folder, "tou_136_202602", "Dem_Corr_bru", "Índice", unit)
    supply, vab = read_series(folder, "vab_136_202602", "Of_Corr_brut_agr", "Índice", unit)
    with (folder.parents[1] / "MANIFEST.csv").open(encoding="utf-8") as manifest:
        hashes = {r["archivo"]: r["sha256"] for r in csv.DictReader(manifest)}
    for item in (source, tou, vab):
        if hashes.get("bce/cuentas_nacionales/" + item["archivo"]) != item["sha256"]:
            raise ValueError(f"Libro BCE fuera del manifiesto: {item['archivo']}")
    rows = []
    for year in range(2012, 2025):
        key = "2024 (p)" if year == 2024 else str(year)
        rows.append(
            dict(
                anio=year,
                millones_usd=annual[key].quantize(Decimal("0.000001")),
                metodo="anual_provisional" if year == 2024 else "anual",
                fuentes=json.dumps([source]),
            )
        )
    rows.append(
        dict(
            anio=2025,
            millones_usd=annual_total(demand, supply),
            metodo="suma_trimestral_bruta",
            fuentes=json.dumps([tou, vab]),
        )
    )
    return rows


def load_pib(connection, rows):
    require_local_postgres(connection)
    statement = text("""
        INSERT INTO public.bce_pib_nominal AS vigente
        (anio, millones_usd, metodo, fuentes)
        VALUES (:anio, :millones_usd, :metodo, CAST(:fuentes AS jsonb))
        ON CONFLICT (anio) DO UPDATE SET millones_usd=excluded.millones_usd,
            metodo=excluded.metodo, fuentes=excluded.fuentes
        WHERE (vigente.millones_usd, vigente.metodo, vigente.fuentes)
        IS DISTINCT FROM (excluded.millones_usd, excluded.metodo, excluded.fuentes)
    """)
    return sum(connection.execute(statement, row).rowcount for row in rows)
