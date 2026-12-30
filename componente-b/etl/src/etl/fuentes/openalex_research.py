"""Producción científica con autoría ecuatoriana en IA y ciencia de datos (OpenAlex, CC0).

OpenAlex clasifica cada trabajo automáticamente. Se usan dos definiciones explícitas:
- **IA estricta**: tema principal en el subcampo 1702 «Artificial Intelligence» de la
  taxonomía de temas de OpenAlex (un tema por trabajo).
- **IA amplia**: concepto C154945302 «Artificial intelligence» asignado al trabajo (puede ser
  secundario; sobreestima).
Además: aprendizaje automático (concepto C119857082), ciencia de datos (C2522767166) y visión
por computador (subcampo 1707). El denominador es el total de trabajos con al menos un autor de
una institución ecuatoriana. Las cifras cambian cuando OpenAlex reindexa: cada consulta se guarda
con su fecha y su URL.
"""

from __future__ import annotations

import json
import urllib.parse
from collections.abc import Callable

API = "https://api.openalex.org/"
YEARS = "2015-2025"
COUNTRY = "authorships.countries:EC"
DEFINITIONS = {
    "total": "",
    "ia_estricta": "primary_topic.subfield.id:1702",
    "ia_amplia": "concepts.id:C154945302",
    "aprendizaje_automatico": "concepts.id:C119857082",
    "ciencia_de_datos": "concepts.id:C2522767166",
    "vision_por_computador": "primary_topic.subfield.id:1707",
}


def _filter(extra: str) -> str:
    return ",".join(x for x in (COUNTRY, f"publication_year:{YEARS}", extra) if x)


def queries() -> dict[str, str]:
    """URL de cada consulta (agrupaciones por año, temas, acceso abierto, instituciones y
    colaboración internacional)."""
    urls = {
        f"anual.{name}": f"{API}works?" + urllib.parse.urlencode(
            {"filter": _filter(extra), "group_by": "publication_year"})
        for name, extra in DEFINITIONS.items()
    }  # fmt: skip
    strict = _filter(DEFINITIONS["ia_estricta"])
    for key, group in (("temas", "primary_topic.id"), ("acceso_abierto", "open_access.is_oa"),
                       ("instituciones", "authorships.institutions.lineage"),
                       ("paises_por_trabajo", "countries_distinct_count")):  # fmt: skip
        urls[f"ia_estricta.{key}"] = f"{API}works?" + urllib.parse.urlencode(
            {"filter": strict, "group_by": group}
        )
    return urls


def fetch(get: Callable[[str], bytes]) -> dict[str, dict]:
    return {key: json.loads(get(url)) for key, url in queries().items()}


def institution_countries_url(ids: list[str]) -> str:
    short = "|".join(i.rsplit("/", 1)[-1] for i in ids)
    return f"{API}institutions?" + urllib.parse.urlencode(
        {"filter": f"openalex:{short}", "select": "id,display_name,country_code",
         "per_page": len(ids)})  # fmt: skip


def summarize(responses: dict[str, dict], countries: dict[str, str]) -> dict:
    """Series anuales, participación por cada mil trabajos y perfil de la IA estricta."""

    def groups(key):
        return responses[key]["group_by"]

    annual = {name: {int(g["key"]): g["count"] for g in groups(f"anual.{name}")}
              for name in DEFINITIONS}  # fmt: skip
    years = sorted(annual["total"])

    def per_thousand(name, year):
        return round(1000 * annual[name].get(year, 0) / annual["total"][year], 2)

    series = [
        {"anio": y, **{k: annual[k].get(y, 0) for k in DEFINITIONS},
         "ia_estricta_por_mil": per_thousand("ia_estricta", y),
         "ia_amplia_por_mil": per_thousand("ia_amplia", y)}
        for y in years
    ]  # fmt: skip
    oa = {g["key"]: g["count"] for g in groups("ia_estricta.acceso_abierto")}
    countries_per_work = {int(g["key"]): g["count"]
                          for g in groups("ia_estricta.paises_por_trabajo")
                          if str(g["key"]).isdigit()}  # fmt: skip
    total_strict = sum(annual["ia_estricta"].values())
    institutions = [
        {"institucion": g["key_display_name"], "trabajos": g["count"]}
        for g in groups("ia_estricta.instituciones")
        if countries.get(g["key"]) == "EC"
    ][:15]
    return {
        "serie": series,
        "ia_estricta_2015_2025": total_strict,
        "temas_principales": [
            {"tema": g["key_display_name"], "trabajos": g["count"]}
            for g in groups("ia_estricta.temas")[:12]
        ],  # fmt: skip
        "acceso_abierto": round(oa.get("true", 0) / max(1, sum(oa.values())), 4),
        "colaboracion_internacional": round(
            sum(v for k, v in countries_per_work.items() if k > 1) / max(1, total_strict), 4
        ),
        "instituciones_ecuatorianas": institutions,
    }
