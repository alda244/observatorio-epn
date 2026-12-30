"""Estadísticas TIC empresariales de ENESEM (INEC), publicadas por `etl historico enesem-tic`.

Son agregados por sector económico o tamaño de empresa; nunca se atribuyen a una empresa."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from api.config import (
    academic_offer_file,
    ai_observatory_file,
    business_intelligence_file,
    digital_government_file,
    digital_indices_file,
    digital_registries_file,
    digital_skills_file,
    forecasting_file,
    foreign_trade_file,
    household_tic_file,
    industrial_property_file,
    innovation_survey_file,
    key_findings_file,
    smart_cities_file,
    technology_ecosystem_file,
    technology_presence_file,
    technology_procurement_file,
    tic_context_file,
    tic_projection_file,
    tic_series_file,
)


@lru_cache(maxsize=16)  # un artefacto por función de este módulo; con 2 se expulsaban entre sí
def _load(path: str, stamp: int) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _artifact(path: Path) -> dict | None:
    return _load(str(path), path.stat().st_mtime_ns) if path.is_file() else None


def tic_context(table: str | None = None, dimension: str | None = None) -> dict | None:
    data = _artifact(tic_context_file())
    if data is None:
        return None
    records = [
        r
        for r in data["registros"]
        if (table is None or r["cuadro"] == table)
        and (dimension is None or r["dimension"] == dimension)
    ]
    return {k: v for k, v in data.items() if k != "registros"} | {"registros": records}


def tic_series(concept: str | None = None, dimension: str | None = None) -> dict | None:
    """Serie armonizada 2016–2024 (conceptos equivalentes entre cuestionarios)."""
    data = _artifact(tic_series_file())
    if data is None:
        return None
    records = [
        r
        for r in data["registros"]
        if (concept is None or r["concepto"] == concept)
        and (dimension is None or r["dimension"] == dimension)
    ]
    return {k: v for k, v in data.items() if k != "registros"} | {"registros": records}


def tic_projection(concept: str | None = None) -> dict | None:
    """Proyección exploratoria del total nacional: observados, estimaciones, método y error."""
    data = _artifact(tic_projection_file())
    if data is None:
        return None
    concepts = {k: v for k, v in data["conceptos"].items() if concept is None or k == concept}
    return {k: v for k, v in data.items() if k != "conceptos"} | {"conceptos": concepts}


def digital_skills() -> dict | None:
    """Registro de habilidades digitales del MINTEL (2021): proporciones descriptivas."""
    return _artifact(digital_skills_file())


def smart_cities(year: int | None = None) -> dict | None:
    """Madurez de ciudades inteligentes (MINTEL): GAD municipales, no empresas ni hogares."""
    data = _artifact(smart_cities_file())
    if data is None:
        return None
    if year is None:
        return data
    return data | {
        "ediciones": {y: e for y, e in data["ediciones"].items() if y == str(year)},
        "internet_cantones": [r for r in data["internet_cantones"] if r["anio"] == year],
    }


def technology_procurement() -> dict | None:
    """Contratación pública tecnológica (SERCOP, CPC por ítem): indicadores y evidencia."""
    return _artifact(technology_procurement_file())


def technology_ecosystem() -> dict | None:
    """Ecosistema de empresas tecnológicas de la cohorte con denominadores REEM."""
    return _artifact(technology_ecosystem_file())


def academic_offer() -> dict | None:
    """Oferta académica TIC vigente de las IES (SENESCYT, licencia no comercial)."""
    return _artifact(academic_offer_file())


def foreign_trade() -> dict | None:
    """Importaciones aduaneras del SENAE agregadas, con bienes TIC por categoría y origen."""
    data = _artifact(foreign_trade_file())
    if data is None:
        return None
    courier = _artifact(foreign_trade_file().with_name("importaciones_simplificado.json"))
    keys = ("fuente", "anual", "tic_por_anio_y_categoria", "recibos", "limites")
    simplified = None if courier is None else {k: courier[k] for k in keys if k in courier}
    return data | {"regimen_simplificado": simplified}


def technology_presence() -> dict | None:
    """Presencia tecnológica declarada por las empresas con sitio verificado (experimental)."""
    return _artifact(technology_presence_file())


def key_findings() -> dict | None:
    """Hallazgos verificados, cada uno con su cifra, advertencia, fuente y vista del portal."""
    return _artifact(key_findings_file())


def innovation_survey() -> dict | None:
    """Encuesta ACTI 2012–2014: gasto en ciencia, tecnología e innovación y en las empresas."""
    return _artifact(innovation_survey_file())


def business_intelligence() -> dict | None:
    """Inteligencia empresarial de la cohorte con control de supervivencia y selección."""
    return _artifact(business_intelligence_file())


def ai_observatory() -> dict | None:
    """Observatorio de IA: conocimiento, investigación, inversión pública y adopción."""
    return _artifact(ai_observatory_file())


def digital_indices() -> dict | None:
    """Índices compuestos exploratorios de madurez digital por población comparable."""
    return _artifact(digital_indices_file())


def forecasting() -> dict | None:
    """Evaluación de modelos de pronóstico por serie (validación temporal e intervalos)."""
    return _artifact(forecasting_file())


def digital_government() -> dict | None:
    """Trámites registrados en gob.ec por tipo de institución y disponibilidad digital."""
    return _artifact(digital_government_file())


def digital_registries() -> dict | None:
    """Catastros del SRI de economía digital: conteos de registros, no ventas."""
    return _artifact(digital_registries_file())


def industrial_property() -> dict | None:
    """Solicitudes de propiedad industrial (SENADI): conteos anuales, no concesiones."""
    return _artifact(industrial_property_file())


def household_tic(indicator: str | None = None, year: int | None = None) -> dict | None:
    """ENEMDU TIC (hogares y personas): estimaciones con error estándar, validación y serie."""
    data = _artifact(household_tic_file())
    if data is None:
        return None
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
