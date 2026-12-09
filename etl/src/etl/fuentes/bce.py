"""Cuentas nacionales BCE (6 xlsx) -> Plata, formato largo.

El BCE no tiene un formato unico entre archivos: unas hojas llevan el
periodo en las filas (series por columna, ej. `vab_136_202602.xlsx`) y otras
lo llevan en las columnas (identificadores CIIU por fila, ej.
`bam_mei_2018_2024p.xlsx`). Esta capa detecta la forma por hoja y la vuelve
larga (identificadores, periodo, valor); no intenta mapear las categorias a
los cinco sectores de la cohorte -- eso es trabajo de Oro, fuera de esta
fase. Hojas de portada/indice, o sin un encabezado reconocible, se registran
como omitidas en vez de fallar en silencio.
"""

from __future__ import annotations

import re
from pathlib import Path

import polars as pl
from python_calamine import CalamineWorkbook

from etl.common import guardar_json, log
from etl.pipeline.historical.shared import CRUDO_BCE, PLATA_HISTORICO, write_parquet

DESTINO = PLATA_HISTORICO / "bce"
ORIGEN = CRUDO_BCE / "cuentas_nacionales"
OMITIR_HOJAS = {"portada", "indice", "índice"}
YEAR_RE = re.compile(r"^(19|20)\d{2}(\s*\(\w+\))?$")
PERIOD_RE = re.compile(r"^(19|20)\d{2}(\.(I|II|III|IV|[1-4]))?$")


def _is_year_header(cell) -> bool:
    if isinstance(cell, float) and cell.is_integer():
        return 1900 <= cell <= 2100
    if isinstance(cell, str):
        return bool(YEAR_RE.match(cell.strip()))
    return False


def _find_header_row(rows: list[list], max_scan: int = 6) -> int | None:
    best_idx, best_count = None, 0
    for i, row in enumerate(rows[:max_scan]):
        count = sum(_is_year_header(c) for c in row)
        if count > best_count:
            best_idx, best_count = i, count
    return best_idx if best_count >= 2 else None


def _tidy_shape_columnas(rows: list[list], header_idx: int) -> list[dict]:
    """Periodo en columnas: identificadores (ej. CIIU) por fila."""
    header = rows[header_idx]
    year_cols = [i for i, c in enumerate(header) if _is_year_header(c)]
    id_cols = [i for i in range(len(header)) if i not in year_cols]
    records: list[dict] = []
    carry: dict[int, object] = {}
    for row in rows[header_idx + 1 :]:
        if not row or all(c in (None, "") for c in row):
            continue
        for i in id_cols:
            v = row[i] if i < len(row) else None
            if v not in (None, ""):
                carry[i] = v
        ids = {
            str(header[i]).strip() if header[i] else f"columna_{i}": carry.get(i) for i in id_cols
        }
        for i in year_cols:
            v = row[i] if i < len(row) else None
            if v in (None, ""):
                continue
            periodo = (
                str(int(header[i])) if isinstance(header[i], float) else str(header[i]).strip()
            )
            records.append({**ids, "periodo": periodo, "valor": v})
    return records


def _looks_like_period(cell) -> bool:
    if isinstance(cell, float) and cell.is_integer():
        return 1900 <= cell <= 2100
    if isinstance(cell, (int, str)):
        return bool(PERIOD_RE.match(str(cell).strip()))
    return False


def _tidy_shape_filas(rows: list[list]) -> list[dict]:
    """Periodo en filas: series por columna."""
    header = rows[0]
    data_start = next(
        (i for i, r in enumerate(rows[1:], start=1) if r and _looks_like_period(r[0])),
        None,
    )
    if data_start is None:
        return []
    records: list[dict] = []
    for row in rows[data_start:]:
        if not row or row[0] in (None, ""):
            continue
        periodo = str(int(row[0])) if isinstance(row[0], float) else str(row[0]).strip()
        for i, h in enumerate(header[1:], start=1):
            if not h or i >= len(row):
                continue
            v = row[i]
            if v in (None, ""):
                continue
            records.append({"serie": str(h).strip(), "periodo": periodo, "valor": v})
    return records


def tidy_sheet(rows: list[list], sheet_name: str) -> list[dict]:
    if sheet_name.strip().lower() in OMITIR_HOJAS:
        return []
    header_idx = _find_header_row(rows)
    if header_idx is not None:
        return _tidy_shape_columnas(rows, header_idx)
    return _tidy_shape_filas(rows)


def clean_file(path: Path) -> tuple[pl.DataFrame, dict]:
    workbook = CalamineWorkbook.from_path(str(path))
    all_records = []
    omitted, used = [], []
    for sheet_name in workbook.sheet_names:
        rows = workbook.get_sheet_by_name(sheet_name).to_python()
        records = tidy_sheet(rows, sheet_name)
        if records:
            for r in records:
                r["hoja"] = sheet_name
            all_records.extend(records)
            used.append(sheet_name)
        else:
            omitted.append(sheet_name)
    if not all_records:
        return pl.DataFrame(), {"hojas_usadas": used, "hojas_omitidas": omitted, "filas": 0}

    frame = pl.DataFrame(all_records, infer_schema_length=None)
    id_cols = [c for c in frame.columns if c not in ("periodo", "valor", "hoja")]
    frame = frame.with_columns(
        pl.col("valor").cast(pl.Float64, strict=False).cast(pl.Decimal(38, 6)).alias("valor"),
        *(pl.col(c).cast(pl.String) for c in id_cols),
    )
    quality = {
        "hojas_usadas": used,
        "hojas_omitidas": omitted,
        "filas": frame.height,
        "valor_nulo": int(frame["valor"].null_count()),
    }
    return frame, quality


def run() -> dict:
    resumen = {}
    for path in sorted(ORIGEN.glob("*.xlsx")):
        frame, quality = clean_file(path)
        if frame.height:
            write_parquet(frame, DESTINO / f"{path.stem}.parquet", {"fuente": path.name})
        resumen[path.stem] = quality
        log.info(
            "bce %s: %s filas, hojas omitidas %s",
            path.stem,
            frame.height,
            quality["hojas_omitidas"],
        )
    guardar_json(DESTINO / "resumen.json", resumen)
    return resumen


if __name__ == "__main__":
    run()
