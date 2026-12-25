"""Estadísticas TIC empresariales de ENESEM (INEC), publicadas por `etl historico enesem-tic`.

Son agregados por sector económico o tamaño de empresa; nunca se atribuyen a una empresa."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from api.config import tic_context_file, tic_series_file


@lru_cache(maxsize=2)
def _load(path: str, stamp: int) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def tic_context(table: str | None = None, dimension: str | None = None) -> dict | None:
    path = tic_context_file()
    if not path.is_file():
        return None
    data = _load(str(path), path.stat().st_mtime_ns)
    records = [
        r
        for r in data["registros"]
        if (table is None or r["cuadro"] == table)
        and (dimension is None or r["dimension"] == dimension)
    ]
    return {k: v for k, v in data.items() if k != "registros"} | {"registros": records}


def tic_series(concept: str | None = None, dimension: str | None = None) -> dict | None:
    """Serie armonizada 2016–2024 (conceptos equivalentes entre cuestionarios)."""
    path = tic_series_file()
    if not path.is_file():
        return None
    data = _load(str(path), path.stat().st_mtime_ns)
    records = [
        r
        for r in data["registros"]
        if (concept is None or r["concepto"] == concept)
        and (dimension is None or r["dimension"] == dimension)
    ]
    return {k: v for k, v in data.items() if k != "registros"} | {"registros": records}
