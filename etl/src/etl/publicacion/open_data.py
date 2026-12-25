"""Catálogo de datos abiertos preparado en local (sin publicar en servicios externos).

Separa tres estados por producto: **elegible** (licencia abierta comprobada en la fuente oficial y
sin datos de fuentes cerradas), **preparado** (CSV, metadatos y validación generados aquí) y
**publicado** (servido en una URL pública definitiva; hoy ninguno). Que el API público responda
un dato no autoriza su redistribución: la elegibilidad depende solo de la licencia de origen.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path

from etl.publicacion.ckan import LICENSES

LICENSE_URLS = {
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC-BY-3.0-EC": "https://creativecommons.org/licenses/by/3.0/ec/",
    "CC-BY": "https://creativecommons.org/licenses/by/4.0/",
}
CLOSED_COLUMNS = {"expediente", "razon_social", "nombre"}  # selección o datos SCVS


def _inec(**extra) -> dict:
    return {
        "editor": LICENSES["INEC"]["atribucion"],
        "licencia": "CC-BY-4.0",
        "evidencia_licencia": LICENSES["INEC"]["evidencia"],
        **extra,
    }


# Productos sustantivamente distintos (no se cuentan formatos, filtros ni vistas).
DATASETS = [
    {
        "id": "inec-reem-estadisticas",
        "titulo": "Estadísticas agregadas del Registro Estadístico de Empresas (REEM)",
        "descripcion": "Agregados por año, territorio, actividad y población de empresas, "
        "calculados desde los microdatos anonimizados del REEM.",
        "temporal": "2006–2025",
        "granularidad": "Agregado por territorio, actividad y tamaño",
        "relacion": "Distinto de los tabulados oficiales: agregados propios desde microdatos.",
        **_inec(),
    },
    {
        "id": "inec-reem-tabulados",
        "titulo": "Tabulados oficiales del REEM",
        "descripcion": "Cuadros publicados por el INEC para el REEM, normalizados por cuadro, "
        "categoría y serie.",
        "temporal": "Según cada cuadro (edición vigente)",
        "granularidad": "Cuadro oficial",
        "relacion": "Misma fuente que las estadísticas REEM, contenido distinto (93 cuadros).",
        **_inec(),
    },
    {
        "id": "inec-enesem-tomo1-2024",
        "titulo": "ENESEM 2024, Tomo I: principales variables por sección CIIU",
        "descripcion": "Empresas, personal ocupado, remuneraciones, producción y otras "
        "variables del cuadro C1-A, con su reproducción desde microdatos.",
        "temporal": "2024",
        "granularidad": "Sección CIIU",
        "relacion": "Variables económicas; no se superpone con el módulo TIC.",
        **_inec(),
    },
    {
        "id": "inec-enesem-tic-cuadros-2024",
        "titulo": "ENESEM 2024, módulo TIC: cuadros oficiales",
        "descripcion": "20 cuadros oficiales de uso de TIC por sector económico y tamaño.",
        "temporal": "2024",
        "granularidad": "Sector económico y tamaño",
        "relacion": "Comparte con la serie armonizada solo el año 2024 de 13 conceptos.",
        **_inec(),
    },
    {
        "id": "inec-enesem-tic-serie-2016-2024",
        "titulo": "Serie armonizada de indicadores TIC empresariales 2016–2024",
        "descripcion": "13 conceptos equivalentes entre los cuestionarios 2016–2021 y "
        "2022–2024, expandidos con el factor de la encuesta y validados contra el cuadro 1-A.",
        "temporal": "2016–2024",
        "granularidad": "Total, sector y tamaño",
        "relacion": "Serie temporal de 7 ediciones; producto derivado de los microdatos.",
        **_inec(),
    },
    {
        "id": "sercop-adjudicaciones-cohorte",
        "titulo": "Adjudicaciones SERCOP de las empresas de la cohorte",
        "descripcion": "Adjudicaciones y montos por año y entidad contratante.",
        "temporal": "2015–2026",
        "granularidad": "Empresa, año y entidad",
        "editor": LICENSES["SERCOP"]["atribucion"],
        "licencia": "CC-BY-3.0-EC",
        "evidencia_licencia": LICENSES["SERCOP"]["evidencia"],
        "condicion": "La selección de empresas proviene de la cohorte SCVS (sin licencia); "
        "publicar el subconjunto revela esa selección. Requiere decisión.",
    },
    {
        "id": "sri-establecimientos-cohorte",
        "titulo": "Resumen de establecimientos SRI de las empresas de la cohorte",
        "descripcion": "Establecimientos publicados, provincias y fechas por RUC.",
        "temporal": "Corte vigente",
        "granularidad": "Empresa",
        "editor": LICENSES["SRI"]["atribucion"],
        "licencia": "CC-BY",
        "evidencia_licencia": LICENSES["SRI"]["evidencia"],
        "condicion": "Licencia CC BY sin versión en el catálogo nacional y selección por la "
        "cohorte SCVS. Requiere decisión.",
    },
]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def to_csv(columns: list[str], rows: list[list]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return buffer.getvalue()


def validate(meta: dict, columns: list[str], rows: list[list], csv_text: str) -> list[str]:
    """Problemas del conjunto preparado; lista vacía si cumple."""
    problems = []
    if meta.get("condicion"):
        problems.append("condicionado")
    if meta["licencia"] not in LICENSE_URLS:
        problems.append("licencia_no_abierta")
    if not meta.get("evidencia_licencia") or not all(
        u.startswith("https://") for u in meta["evidencia_licencia"]
    ):
        problems.append("sin_evidencia_de_licencia")
    if not columns or len(set(columns)) != len(columns):
        problems.append("esquema_invalido")
    if CLOSED_COLUMNS & set(columns):
        problems.append("columnas_de_fuente_cerrada")
    if not rows:
        problems.append("sin_filas")
    if any(len(r) != len(columns) for r in rows):
        problems.append("filas_irregulares")
    reread = list(csv.reader(io.StringIO(csv_text)))
    if reread[0] != columns or len(reread) - 1 != len(rows):
        problems.append("csv_no_coincide_con_la_fuente")
    if meta.get("filas_fuente") is not None and meta["filas_fuente"] != len(rows):
        problems.append("conteo_distinto_de_la_fuente")
    return problems


def metadata(meta: dict, columns: list[str], rows: list[list], csv_text: str) -> dict:
    """Metadatos con correspondencia DCAT (dct:title, dct:license, dcat:distribution…)."""
    return {
        "identificador": meta["id"],
        "titulo": meta["titulo"],
        "descripcion": meta["descripcion"],
        "editor": meta["editor"],
        "licencia": meta["licencia"],
        "licencia_url": LICENSE_URLS.get(meta["licencia"]),
        "evidencia_licencia": meta["evidencia_licencia"],
        "atribucion": f"Fuente: {meta['editor']}. Procesado por el Observatorio EPN.",
        "cobertura_temporal": meta["temporal"],
        "cobertura_espacial": "Ecuador",
        "granularidad": meta["granularidad"],
        "procedencia": meta.get("procedencia"),
        "preparado_en": date.today().isoformat(),
        "esquema": [{"nombre": c} for c in columns],
        "distribucion": {
            "formato": "CSV",
            "tipo_medio": "text/csv; charset=utf-8",
            "archivo": "datos.csv",
            "bytes": len(csv_text.encode("utf-8")),
            "sha256": _sha(csv_text),
            "filas": len(rows),
            "url_descarga": None,
        },
        "estado": {"elegible": not meta.get("condicion"), "preparado": True, "publicado": False},
        "relacion_con_otros_conjuntos": meta.get("relacion"),
    }


def prepare(loaders: dict[str, Callable[[], tuple[list[str], list[list], dict]]], target: Path):
    """Genera CSV, metadatos y validación de los conjuntos elegibles con cargador."""
    target.mkdir(parents=True, exist_ok=True)
    catalog = []
    for meta in DATASETS:
        entry = {
            "identificador": meta["id"],
            "titulo": meta["titulo"],
            "licencia": meta["licencia"],
        }
        if meta.get("condicion") or meta["id"] not in loaders:
            entry |= {
                "elegible": False,
                "preparado": False,
                "publicado": False,
                "motivo": meta.get("condicion", "Sin cargador"),
            }
            catalog.append(entry)
            continue
        columns, rows, source = loaders[meta["id"]]()
        full = meta | source
        text = to_csv(columns, rows)
        problems = validate(full, columns, rows, text)
        folder = target / meta["id"]
        folder.mkdir(exist_ok=True)
        (folder / "datos.csv").write_text(text, encoding="utf-8")
        described = metadata(full, columns, rows, text)
        (folder / "metadatos.json").write_text(
            json.dumps(described, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        entry |= {
            "elegible": True,
            "preparado": not problems,
            "publicado": False,
            "filas": len(rows),
            "sha256": described["distribucion"]["sha256"],
            "problemas": problems,
        }
        catalog.append(entry)
    summary = {
        "preparado_en": date.today().isoformat(),
        "nota": "Preparado en local; ningún conjunto está publicado en un servicio externo.",
        "conjuntos": catalog,
        "elegibles": sum(1 for c in catalog if c["elegible"]),
        "preparados": sum(1 for c in catalog if c["preparado"]),
        "publicados": 0,
    }
    (target / "catalogo.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary
