"""Herramienta única de validación humana (identidad empresarial y contratación tecnológica).

Genera un HTML autónomo, sin servidor: cada lote trae sus casos, la evidencia que se muestra,
los veredictos posibles y su diseño muestral. El avance se guarda en el navegador y se exporta
o importa en CSV. La clasificación automática se muestra solo después del veredicto. Nunca se
rellenan veredictos: las métricas se calculan con lo que el revisor registra.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

IDENTITY_VERDICTS = [
    ["correcto", "Correcto: el sitio es de esta persona jurídica"],
    ["marca_comercial", "Marca comercial de la misma empresa"],
    ["grupo_empresarial", "Sitio del grupo o de una empresa relacionada"],
    ["dominio_compartido", "Dominio compartido por varias empresas"],
    ["incorrecto", "Incorrecto: el sitio es de otra empresa"],
    ["no_determinable", "No determinable con la evidencia disponible"],
]
PROCUREMENT_VERDICTS = [
    ["si", "Sí: es una compra tecnológica (la mayoría de su objeto es TIC)"],
    ["no", "No: el objeto principal no es tecnológico"],
    ["no_determinable", "No determinable con la evidencia del portal"],
]
PROCUREMENT_CATEGORIES = [
    "Equipos informáticos", "Partes y suministros informáticos", "Arriendo de equipos informáticos",
    "Mantenimiento de equipos informáticos", "Equipos de redes y telecomunicaciones",
    "Software y licencias", "Servicios de TI", "Telecomunicaciones e internet",
    "Datos e información en línea", "Otra (no tecnológica)",
]  # fmt: skip


def identity_lot(rows: list[dict], *, seed: str, population: int) -> dict:
    return {
        "id": "identidad", "label": "Identidad empresarial", "rows": rows,
        "columns": list(rows[0]) if rows else [], "seed": seed, "population": population,
        "key": "expediente", "title": "razon_social",
        "subtitle": ["dominio", "ruc_referencia"],
        "search": ["razon_social", "ruc_referencia", "expediente", "dominio"],
        "fields": [
            ["Expediente", "expediente", "text"], ["RUC", "ruc_referencia", "text"],
            ["Nombre comercial (SRI)", "nombre_comercial_sri", "text"],
            ["Sitio", "enlace_del_sitio", "link"],
            ["Páginas capturadas", "paginas_para_revisar", "links"],
            ["Cómo se aceptó", "como_se_acepto", "text"],
            ["Quién declaró el dominio", "fuente_del_dominio", "text"],
            ["Fuente del dominio", "enlace_de_la_fuente", "link"],
            ["RUC visible en páginas", "ruc_visible_en_paginas", "text"],
            ["Razón social visible", "razon_social_visible_en_paginas", "text"],
            ["Otros RUC en páginas", "otros_ruc_en_paginas", "text"],
            ["Empresas con el mismo dominio", "empresas_con_el_mismo_dominio", "text"],
            ["Consulta de RUC (SRI)", "https://srienlinea.sri.gob.ec/sri-en-linea/SriRucWeb/"
             "ConsultaRuc/Consultas/consultaRuc", "template"],
        ],
        "verdicts": IDENTITY_VERDICTS,
        "decided": [v for v, _ in IDENTITY_VERDICTS if v != "no_determinable"],
        "hits": [["Precisión estricta (correcto)", ["correcto"], None],
                 ["Precisión amplia (correcto + marca)", ["correcto", "marca_comercial"], None]],
        "stratum": "estrato", "size": "tamano_del_estrato",
        "auto": ["clasificacion_automatica", "motivo_clasificacion"],
        "export": {"revisor": "revisor", "veredicto": "veredicto", "observacion": "observacion",
                   "fecha": "fecha_revision"},
        "note": "Estimador estratificado con corrección por población finita. Cifra oficial: "
        "etl historico evaluar-perfiles --anotaciones <CSV exportado>.",
    }  # fmt: skip


def procurement_lot(rows: list[dict], *, seed: str, population: int) -> dict:
    return {
        "id": "contratacion", "label": "Contratación tecnológica", "rows": rows,
        "columns": list(rows[0]) if rows else [], "seed": seed, "population": population,
        "key": "ocid", "title": "descripcion", "subtitle": ["anio", "entidad"],
        "search": ["ocid", "entidad", "descripcion", "cpc_evidencia"],
        "fields": [
            ["ocid", "ocid", "text"], ["Año", "anio", "text"], ["Entidad", "entidad", "text"],
            ["Objeto", "descripcion", "text"], ["Código del proceso", "titulo", "text"],
            ["CPC tecnológicos de los ítems", "cpc_evidencia", "text"],
            ["Estrato de muestreo", "estrato", "text"],
            ["Buscar en el portal del SERCOP", "https://www.compraspublicas.gob.ec/"
             "ProcesoContratacion/compras/PC/buscarProceso.cpe?codigo={titulo}", "template"],
        ],
        "verdicts": PROCUREMENT_VERDICTS,
        "extra": {"label": "Categoría correcta (si es tecnológica)",
                  "options": PROCUREMENT_CATEGORIES},
        "decided": ["si", "no"],
        "hits": [["Precisión de «tecnológico» en los grupos (estratos disjuntos)", ["si"],
                  ["grupo:"]],
                 ["Tecnológicos entre los candidatos solo por texto", ["si"],
                  ["candidato_solo_texto"]]],
        "stratum": "estrato", "size": "tamano_del_estrato",
        "auto": ["categoria_asignada", "banderas"],
        "export": {"revisor": "revisor", "veredicto": "es_tecnologico_humano",
                   "observacion": "nota", "fecha": "fecha_revision",
                   "extra": "categoria_correcta_humana"},
        "note": "Los estratos «grupo:» son disjuntos y se combinan con pesos N_h; los de banderas, "
        "componentes y candidatos se leen por separado (un proceso puede pertenecer a varios). "
        "Cifra oficial: etl historico evaluar-contratacion --anotaciones <CSV exportado>.",
    }  # fmt: skip


def review_tool_html(lots: list[dict]) -> str:
    payload = json.dumps(lots, ensure_ascii=False).replace("</", "<\\/")
    template = Path(__file__).with_name("revision_validacion.html").read_text(encoding="utf-8")
    return template.replace("__DATA__", payload)


def wilson(hits: int, n: int) -> list[float] | None:
    if not n:
        return None
    z, p = 1.96, hits / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(p, 4), round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def stratified_precision(rows: list[dict], verdict: str, hits: set[str], decided: set[str],
                         prefix: str = "") -> dict | None:  # fmt: skip
    """Proporción estratificada (pesos N_h, corrección por población finita, varianza con
    corrección de Laplace) sobre los estratos que empiezan por `prefix`."""
    strata: dict[str, dict] = {}
    for row in rows:
        if not row["estrato"].startswith(prefix) or row.get(verdict) not in decided:
            continue
        s = strata.setdefault(row["estrato"], {"size": int(row["tamano_del_estrato"]), "n": 0,
                                               "x": 0})  # fmt: skip
        s["n"] += 1
        s["x"] += row[verdict] in hits
    population = sum(s["size"] for s in strata.values())
    if not population:
        return None
    mean = variance = 0.0
    for s in strata.values():
        weight, p = s["size"] / population, s["x"] / s["n"]
        smoothed = (s["x"] + 1) / (s["n"] + 2)
        fpc = max(0.0, 1 - s["n"] / s["size"])
        mean += weight * p
        variance += weight**2 * fpc * smoothed * (1 - smoothed) / max(s["n"] - 1, 1)
    half = 1.96 * math.sqrt(variance)
    return {"estimacion": round(mean, 4), "ic95": [round(max(0, mean - half), 4),
            round(min(1, mean + half), 4)], "poblacion_cubierta": population,
            "revisados": sum(s["n"] for s in strata.values())}  # fmt: skip
