"""Estadísticas TIC empresariales de ENESEM (INEC), publicadas por `etl historico enesem-tic`.

Son agregados por sector económico o tamaño de empresa; nunca se atribuyen a una empresa."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from api.config import (
    digital_government_file,
    digital_registries_file,
    digital_skills_file,
    forecasting_file,
    household_tic_file,
    industrial_property_file,
    smart_cities_file,
    technology_ecosystem_file,
    technology_procurement_file,
    tic_context_file,
    tic_projection_file,
    tic_series_file,
)


@lru_cache(maxsize=16)  # un artefacto por función de este módulo; con 2 se expulsaban entre sí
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


def tic_projection(concept: str | None = None) -> dict | None:
    """Proyección exploratoria del total nacional: observados, estimaciones, método y error."""
    path = tic_projection_file()
    if not path.is_file():
        return None
    data = _load(str(path), path.stat().st_mtime_ns)
    concepts = {k: v for k, v in data["conceptos"].items() if concept is None or k == concept}
    return {k: v for k, v in data.items() if k != "conceptos"} | {"conceptos": concepts}


def digital_skills() -> dict | None:
    """Registro de habilidades digitales del MINTEL (2021): proporciones descriptivas."""
    path = digital_skills_file()
    if not path.is_file():
        return None
    return _load(str(path), path.stat().st_mtime_ns)


def smart_cities(year: int | None = None) -> dict | None:
    """Madurez de ciudades inteligentes (MINTEL): GAD municipales, no empresas ni hogares."""
    path = smart_cities_file()
    if not path.is_file():
        return None
    data = _load(str(path), path.stat().st_mtime_ns)
    if year is None:
        return data
    return data | {
        "ediciones": {y: e for y, e in data["ediciones"].items() if y == str(year)},
        "internet_cantones": [r for r in data["internet_cantones"] if r["anio"] == year],
    }


def technology_procurement() -> dict | None:
    """Contratación pública tecnológica (SERCOP, CPC por ítem): indicadores y evidencia."""
    path = technology_procurement_file()
    if not path.is_file():
        return None
    return _load(str(path), path.stat().st_mtime_ns)


def technology_ecosystem() -> dict | None:
    """Ecosistema de empresas tecnológicas de la cohorte con denominadores REEM."""
    path = technology_ecosystem_file()
    if not path.is_file():
        return None
    return _load(str(path), path.stat().st_mtime_ns)


def _artifact(path: Path) -> dict | None:
    return _load(str(path), path.stat().st_mtime_ns) if path.is_file() else None


def forecasting() -> dict | None:
    """Evaluación de modelos de pronóstico por serie (validación temporal e intervalos)."""
    return _artifact(forecasting_file())


def digital_government() -> dict | None:
    """Trámites registrados en gob.ec por tipo de institución y disponibilidad digital."""
    return _artifact(digital_government_file())


def digital_registries() -> dict | None:
    """Catastros del SRI de economía digital: conteos de registros, no ventas."""
    path = digital_registries_file()
    if not path.is_file():
        return None
    return _load(str(path), path.stat().st_mtime_ns)


def industrial_property() -> dict | None:
    """Solicitudes de propiedad industrial (SENADI): conteos anuales, no concesiones."""
    path = industrial_property_file()
    if not path.is_file():
        return None
    return _load(str(path), path.stat().st_mtime_ns)


def household_tic(indicator: str | None = None, year: int | None = None) -> dict | None:
    """ENEMDU TIC (hogares y personas): estimaciones con error estándar, validación y serie."""
    path = household_tic_file()
    if not path.is_file():
        return None
    data = _load(str(path), path.stat().st_mtime_ns)
    editions = {
        y: {**{k: v for k, v in e.items() if k != "indicadores"},
            "indicadores": {k: v for k, v in e["indicadores"].items()
                            if indicator is None or k == indicator}}
        for y, e in data["ediciones"].items() if year is None or y == str(year)
    }  # fmt: skip
    history = [h for h in data["serie_historica_publicada"]
               if indicator is None or h["indicador"] == indicator]  # fmt: skip
    return {
        k: v for k, v in data.items() if k not in ("ediciones", "serie_historica_publicada")
    } | {
        "ediciones": editions,
        "serie_historica_publicada": history,
    }
