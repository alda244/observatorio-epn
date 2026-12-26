"""Contratación pública tecnológica desde los paquetes OCDS JSON del SERCOP (CC BY 3.0 Ecuador).

Los CSV tabulares del SERCOP no traen los ítems; el JSON sí, con el código CPC de cada ítem
(`tender.items[].classification`, esquema CPC del SERCOP, 9 dígitos). La clasificación es
reproducible y deja evidencia por proceso:

1. **CPC (evidencia principal).** Un proceso es tecnológico si alguno de sus ítems tiene un CPC
   de `TECH_CPC` (prefijo de 5 dígitos, revisado contra las descripciones del SERCOP el
   26-12-2026). `51290` («otros bienes intangibles», que incluye software) exige además una
   palabra de software en la descripción del ítem.
2. **Texto (subcategorías).** Inteligencia artificial, analítica y datos, ciberseguridad, nube y
   gobierno digital se marcan por palabras clave en título, descripción e ítems, solo dentro
   de los procesos tecnológicos. Las coincidencias de texto sin CPC tecnológico quedan como
   candidatos para revisión y no se cuentan.
3. **Control de falsos positivos.** El proceso es tecnológico *principal* si al menos la mitad de
   sus ítems tienen CPC tecnológico; si son menos (por ejemplo, una obra con algunos equipos),
   es un *componente* tecnológico y se informa aparte. Un proceso principal cuyo objeto menciona
   combustible, obra civil, alimentos o vehículos se marca para revisión.

Montos: adjudicado (valor corregido o monto de la adjudicación) y contratado. El SERCOP no
publica ejecución (`contracts.implementation` está vacío en todos los procesos revisados), así
que no hay gasto ejecutado. Un contrato es atípico si supera 10 veces su adjudicación; se
comprueba si equivale a la adjudicación multiplicada por la cantidad del ítem, el mecanismo
observado en los mayores casos.
"""

from __future__ import annotations

import io
import json
import re
import statistics
import unicodedata
import zipfile
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

_HARDWARE = ("45210", "45220", "45230", "45250", "45260", "45270", "45290")
_NETWORK = ("45280", "47211", "47220", "47403")
_TELECOM = ("84110", "84121", "84122", "84131", "84132", "84140", "84150", "84160", "84170",
            "84210", "84220", "84290")  # fmt: skip
TECH_CPC = {
    **dict.fromkeys(_HARDWARE, "Equipos informáticos"),
    "45240": "Partes y suministros informáticos",
    "73124": "Arriendo de equipos informáticos",
    "87130": "Mantenimiento de equipos informáticos",
    **dict.fromkeys(_NETWORK, "Equipos de redes y telecomunicaciones"),
    "51290": "Software y licencias",
    "73310": "Software y licencias",
    **dict.fromkeys(("83141", "83142", "83149", "83150", "83160"), "Servicios de TI"),
    **dict.fromkeys(_TELECOM, "Telecomunicaciones e internet"),
    "84300": "Datos e información en línea",
    "85960": "Datos e información en línea",
}
GROUPS = {
    "Equipos informáticos": "Hardware",
    "Partes y suministros informáticos": "Hardware",
    "Arriendo de equipos informáticos": "Hardware",
    "Mantenimiento de equipos informáticos": "Hardware",
    "Equipos de redes y telecomunicaciones": "Telecomunicaciones",
    "Telecomunicaciones e internet": "Telecomunicaciones",
    "Software y licencias": "Software y servicios de TI",
    "Servicios de TI": "Software y servicios de TI",
    "Datos e información en línea": "Datos",
}
SOFTWARE = re.compile(r"\b(software|programa|aplicaci|sistema|licencia|plataforma|erp|informatic)")
FLAGS = {
    "inteligencia_artificial": re.compile(
        r"inteligencia artificial|machine learning|aprendizaje automatico|redes neuronales|"
        r"vision artificial|chatbot|asistente virtual|reconocimiento facial|"
        r"procesamiento de lenguaje natural|ia generativa"
    ),
    "analitica_datos": re.compile(
        r"analitica|big data|inteligencia de negocios|business intelligence|data warehouse|"
        r"ciencia de datos|mineria de datos|dashboard|base de datos"
    ),
    "ciberseguridad": re.compile(
        r"ciberseguridad|seguridad informatica|seguridad de la informacion|firewall|cortafuegos|"
        r"antivirus|antimalware|ethical hacking|pentest|prueba de penetracion|\bsiem\b|\bsoc\b|"
        r"\bwaf\b|anti ?ddos|endpoint"
    ),
    "nube": re.compile(
        r"\bnube\b|\bcloud\b|\bsaas\b|\biaas\b|\bpaas\b|hosting|alojamiento web|"
        r"centro de datos|data ?center|housing|office 365|microsoft 365|google workspace"
    ),
    "gobierno_digital": re.compile(
        r"transformacion digital|gobierno electronico|gobierno digital|firma electronica|"
        r"tramites? en linea|digitalizacion|expediente electronico|ventanilla (virtual|unica)"
    ),
}
# Tipo de proceso con mención de IA (regla reproducible; requiere revisión humana). El orden
# importa: gana el primer tipo cuyo patrón aparece en el objeto del proceso.
AI_TYPES = (
    ("base_cientifica_con_ia", re.compile(r"base de datos|scopus|citas y resumenes|cientific")),
    ("paquete_con_ia", re.compile(r"workspace|colaboracion|almacenamiento en la nube|"
                                  r"comunicacion, colaboracion|licencias.*y cuentas")),
    ("infraestructura_para_ia", re.compile(r"\bgpu\b|servidor|altas prestaciones|"
                                           r"equipo especializado|equipos especializados|"
                                           r"equipamiento especializado")),
    ("solucion_ia", re.compile(r"inteligencia artificial|chatbot|asistente virtual|"
                               r"ia generativa|agente de|speechbot|machine learning")),
    ("biometria_reconocimiento_facial", re.compile(r"reconocimiento facial|biometric")),
)  # fmt: skip


def ai_type(description: str, flags: list[str]) -> str | None:
    """Tipo de mención de IA a partir del objeto del proceso; «mencion_incidental» si el término
    solo aparece en los ítems o fuera del objeto."""
    if "inteligencia_artificial" not in flags:
        return None
    text = _plain(description)
    if not FLAGS["inteligencia_artificial"].search(text):
        return "mencion_incidental"
    return next((name for name, pattern in AI_TYPES if pattern.search(text)), "mencion_incidental")


REVIEW = re.compile(r"combustible|diesel|construccion de|obra civil|alimento|vehiculo|uniforme")
ATYPICAL_RATIO = 10


def _plain(text) -> str:
    value = unicodedata.normalize("NFKD", str(text or "").lower())
    return " ".join("".join(c for c in value if not unicodedata.combining(c)).split())


def _amount(value) -> Decimal | None:
    if not isinstance(value, dict) or value.get("currency") not in (None, "USD"):
        return None
    try:
        return Decimal(str(value.get("amount"))) if value.get("amount") is not None else None
    except InvalidOperation:
        return None


def objects(stream: io.TextIOBase, chunk: int = 1 << 22):
    """Objetos JSON sucesivos de un arreglo grande sin cargarlo entero (los paquetes del
    SERCOP no traen exactamente un objeto por línea)."""
    decoder = json.JSONDecoder()
    buffer, position = "", 0
    while True:
        while True:
            while position < len(buffer) and buffer[position] in " \r\n\t,[]":
                position += 1
            if position >= len(buffer):
                break
            try:
                item, end = decoder.raw_decode(buffer, position)
            except json.JSONDecodeError:
                break
            yield item
            position = end
        more = stream.read(chunk)
        if not more:
            return
        buffer, position = buffer[position:] + more, 0


def classify(release: dict) -> dict | None:
    """Registro con evidencia si el proceso es tecnológico o candidato por texto; None si no."""
    tender = release.get("tender") or {}
    items = tender.get("items") or [
        i for a in release.get("awards") or [] if isinstance(a, dict) for i in a.get("items") or []
    ]
    evidence, categories = [], Counter()
    for item in items:
        code = str((item.get("classification") or {}).get("id") or "")
        category = TECH_CPC.get(code[:5])
        description = _plain(item.get("description") or "")
        if category == "Software y licencias" and code.startswith("51290"):
            if not SOFTWARE.search(description):
                continue
        if category:
            categories[category] += 1
            evidence.append(code)
    text = _plain(" ".join(str(x) for x in (tender.get("title"), tender.get("description"))))
    text_all = text + " " + " ".join(_plain(i.get("description")) for i in items)
    flags = sorted(name for name, pattern in FLAGS.items() if pattern.search(text_all))
    if not categories and not (set(flags) - {"gobierno_digital"}):
        return None
    awards = [a for a in release.get("awards") or [] if isinstance(a, dict)]
    contracts = [c for c in release.get("contracts") or [] if isinstance(c, dict)]
    awarded = sum((_amount(a.get("correctedValue") or a.get("value")) or 0 for a in awards),
                  Decimal(0))  # fmt: skip
    contracted = sum((_amount(c.get("value")) or 0 for c in contracts), Decimal(0))
    quantity = sum(Decimal(str(i.get("quantity") or 0)) for i in items) if items else Decimal(0)
    atypical = bool(awarded and contracted > awarded * ATYPICAL_RATIO)
    mechanism = bool(
        atypical and quantity and abs(contracted - awarded * quantity) <= contracted / 1000
    )
    category = categories.most_common(1)[0][0] if categories else None
    share = round(sum(categories.values()) / len(items), 4) if items and categories else 0.0
    suppliers = sorted({
        s.get("id") for a in awards for s in a.get("suppliers") or [] if isinstance(s, dict)
        and s.get("id")
    })  # fmt: skip
    parties = [p for p in release.get("parties") or [] if isinstance(p, dict)]
    buyer = next((p for p in parties if "buyer" in (p.get("roles") or [])), {})
    tenderers = tender.get("numberOfTenderers")
    if tenderers is None:
        counted = sum(1 for p in parties if "tenderer" in (p.get("roles") or []))
        tenderers = counted or None
    names = {}
    for party in parties:
        match = re.search(r"(\d{13})", str(party.get("id") or ""))
        # Solo sociedades (tercer dígito 9 privada o 6 pública); personas naturales sin nombre.
        if "supplier" in (party.get("roles") or []) and match and match[1][2] in "69":
            names[match[1]] = " ".join(str(party.get("name") or "").split())
    return {
        "ocid": release.get("ocid"),
        "region_comprador": ((buyer.get("address") or {}).get("region") or "").strip().upper(),
        "oferentes": int(tenderers) if tenderers else None,
        "proveedores_sociedades": names,
        "fecha": str(release.get("date") or "")[:10],
        "entidad": (release.get("buyer") or {}).get("name"),
        "metodo": tender.get("procurementMethodDetails") or tender.get("procurementMethod"),
        "titulo": (tender.get("title") or "")[:160],
        "descripcion": (tender.get("description") or "")[:240],
        "categoria": category,
        "grupo": GROUPS.get(category) if category else None,
        "categorias_items": dict(categories),
        "items": len(items),
        "items_tecnologicos": sum(categories.values()),
        "cpc_evidencia": sorted(set(evidence))[:8],
        "banderas": flags,
        "proporcion_items_tecnologicos": share,
        "alcance": ("principal" if share >= 0.5 else "componente") if category else None,
        "revisar": bool(category and share >= 0.5 and REVIEW.search(text)),
        "tipo_ia": ai_type(tender.get("description") or "", flags),
        "candidato_solo_texto": category is None,
        "monto_adjudicado": str(awarded),
        "monto_contratado": str(contracted),
        "contrato_atipico": atypical,
        "atipico_por_cantidad": mechanism,
        "proveedores": suppliers,
        "con_ejecucion": any(c.get("implementation") for c in contracts),
    }


def process_package(path: Path) -> dict:
    """Registros tecnológicos y totales de control de un paquete anual JSON."""
    year = int(path.stem.removeprefix("releases_"))
    records, total, without_items = [], 0, 0
    atypical = Counter()
    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(".json"))
        with archive.open(name) as raw:
            for package in objects(io.TextIOWrapper(raw, encoding="utf-8")):
                for release in package.get("releases") or []:
                    total += 1
                    tender = release.get("tender") or {}
                    if not tender.get("items"):
                        without_items += 1
                    _check_atypical(release, atypical)
                    record = classify(release)
                    if record:
                        record["anio"] = year
                        records.append(record)
    return {"anio": year, "archivo": path.name, "procesos": total,
            "procesos_sin_items_en_tender": without_items, "atipicos": dict(atypical),
            "registros": records}  # fmt: skip


def _check_atypical(release: dict, counter: Counter) -> None:
    """Cuenta contratos con monto mayor que 10 veces su adjudicación y cuántos equivalen a la
    adjudicación por la cantidad de un ítem o por la suma de cantidades (±0,1 %)."""
    awards = {a.get("id"): _amount(a.get("correctedValue") or a.get("value"))
              for a in release.get("awards") or [] if isinstance(a, dict)}  # fmt: skip
    items = (release.get("tender") or {}).get("items") or []
    quantities = {Decimal(str(i.get("quantity") or 0)) for i in items}
    quantities.add(sum(quantities, Decimal(0)))
    for contract in release.get("contracts") or []:
        if not isinstance(contract, dict):
            continue
        award, amount = awards.get(contract.get("awardID")), _amount(contract.get("value"))
        if not award or not amount or amount <= award * ATYPICAL_RATIO:
            continue
        counter["contratos"] += 1
        if any(q and abs(amount - award * q) <= amount / 1000 for q in quantities):
            counter["adjudicacion_por_cantidad"] += 1


def summarize(packages: list[dict]) -> dict:
    """Indicadores por año, grupo, categoría y subcategoría, sin montos atípicos."""
    years = []
    by_category: dict = defaultdict(lambda: defaultdict(lambda: [0, Decimal(0)]))
    for package in packages:
        tech = [r for r in package["registros"] if r["alcance"] == "principal"]
        clean = [r for r in tech if not r["contrato_atipico"]]
        for record in tech:
            entry = by_category[record["categoria"]][package["anio"]]
            entry[0] += 1
            entry[1] += Decimal(record["monto_adjudicado"])
        flags = Counter(f for r in tech for f in r["banderas"])
        amounts = sorted((Decimal(r["monto_adjudicado"]) for r in tech), reverse=True)
        total = sum(amounts, Decimal(0))
        years.append({
            "anio": package["anio"],
            "procesos": package["procesos"],
            "procesos_tecnologicos": len(tech),
            "participacion_procesos": round(len(tech) / package["procesos"], 4)
            if package["procesos"] else None,
            "monto_adjudicado_usd": str(total),
            "participacion_10_mayores": round(float(sum(amounts[:10]) / total), 4)
            if total else None,
            "monto_contratado_sin_atipicos_usd": str(sum(
                (Decimal(r["monto_contratado"]) for r in clean), Decimal(0))),
            "contratos_atipicos": len(tech) - len(clean),
            "atipicos_por_cantidad": sum(1 for r in tech if r["atipico_por_cantidad"]),
            "por_grupo": dict(Counter(r["grupo"] for r in tech)),
            "subcategorias": dict(flags),
            "marcados_para_revision": sum(1 for r in tech if r["revisar"]),
            "componentes_tecnologicos": sum(1 for r in package["registros"]
                                            if r["alcance"] == "componente"),
            "candidatos_solo_texto": sum(1 for r in package["registros"]
                                         if r["candidato_solo_texto"]),
            "atipicos_todos_los_procesos": package.get("atipicos", {}),
            "con_ejecucion_publicada": sum(1 for r in tech if r["con_ejecucion"]),
            "proveedores_distintos": len({s for r in tech for s in r["proveedores"]}),
            "ia_por_tipo": {
                kind: {"procesos": len(group),
                       "adjudicados": sum(1 for r in group if Decimal(r["monto_adjudicado"]) > 0),
                       "monto_adjudicado_usd": str(sum((Decimal(r["monto_adjudicado"])
                                                        for r in group), Decimal(0)))}
                for kind in sorted({r["tipo_ia"] for r in tech if r["tipo_ia"]})
                for group in [[r for r in tech if r["tipo_ia"] == kind]]
            },  # fmt: skip
        })  # fmt: skip
    return {
        "anios": years,
        "por_categoria": {
            category: {
                str(y): {"procesos": v[0], "monto_adjudicado_usd": str(v[1])}
                for y, v in sorted(values.items())
            }
            for category, values in sorted(by_category.items())
        },  # fmt: skip
    }


def _family(method: str | None) -> str:
    text = _plain(method)
    for key, label in (("catalogo", "Catálogo electrónico"), ("subasta", "Subasta inversa"),
                       ("regimen especial", "Régimen especial"), ("licitacion", "Licitación"),
                       ("cotizacion", "Cotización"), ("menor cuantia", "Menor cuantía"),
                       ("contratacion directa", "Contratación directa"),
                       ("emergencia", "Emergencia"), ("infima", "Ínfima cuantía")):  # fmt: skip
        if key in text:
            return label
    return "Otro o no informado"


def _hhi(amounts: dict[str, Decimal]) -> float | None:
    total = sum(amounts.values(), Decimal(0))
    return round(float(sum((v / total) ** 2 for v in amounts.values())), 4) if total else None


def market_structure(records: list[dict]) -> dict:
    """Competencia, modalidades, territorio y concentración de proveedores y compradores de los
    procesos tecnológicos principales (montos adjudicados; los contratos atípicos no cuentan)."""
    principal = [r for r in records if r["alcance"] == "principal"]
    years: dict[int, dict] = {}
    for year in sorted({r["anio"] for r in principal}):
        group = [r for r in principal if r["anio"] == year]
        known = [r["oferentes"] for r in group if r["oferentes"]]
        suppliers: dict[str, Decimal] = defaultdict(Decimal)
        buyers: dict[str, Decimal] = defaultdict(Decimal)
        for r in group:
            amount = Decimal(r["monto_adjudicado"])
            for s in r["proveedores"] or ["sin_proveedor"]:
                suppliers[s] += amount / max(1, len(r["proveedores"]))
            buyers[r["entidad"] or "sin_entidad"] += amount
        ordered = sorted(suppliers.values(), reverse=True)
        total = sum(ordered, Decimal(0))
        years[year] = {
            "procesos_con_oferentes_conocidos": len(known),
            "un_solo_oferente": round(sum(1 for k in known if k == 1) / len(known), 4)
            if known else None,
            "mediana_oferentes": statistics.median(known) if known else None,
            "hhi_proveedores": _hhi(suppliers),
            "participacion_10_mayores_proveedores": round(float(sum(ordered[:10]) / total), 4)
            if total else None,
            "hhi_compradores": _hhi(buyers),
            "por_modalidad": dict(Counter(_family(r["metodo"]) for r in group).most_common()),
        }  # fmt: skip
    regions: dict[str, list] = defaultdict(lambda: [0, Decimal(0)])
    for r in principal:
        entry = regions[r["region_comprador"] or "SIN PROVINCIA"]
        entry[0] += 1
        entry[1] += Decimal(r["monto_adjudicado"])
    last = max(y for y in years if y < 2026)
    named: dict[str, list] = defaultdict(lambda: [0, Decimal(0), ""])
    for r in (r for r in principal if r["anio"] == last):
        for ruc, name in r["proveedores_sociedades"].items():
            named[ruc][0] += 1
            named[ruc][1] += Decimal(r["monto_adjudicado"]) / max(1, len(r["proveedores"]))
            named[ruc][2] = name
    return {
        "por_anio": years,
        "por_provincia_del_comprador": {
            k: {"procesos": v[0], "monto_adjudicado_usd": str(v[1])}
            for k, v in sorted(regions.items())
        },  # fmt: skip
        "proveedores_principales": {
            "anio": last,
            "filas": [
                {"proveedor": v[2], "procesos": v[0], "monto_adjudicado_usd": round(float(v[1]), 2)}
                for v in sorted(named.values(), key=lambda v: -v[1])[:15]
            ],
        },  # fmt: skip
        "nota": "Montos adjudicados; con varios proveedores el monto se reparte en partes iguales. "
        "Solo se nombran proveedores sociedades; las personas naturales cuentan sin nombre. Los "
        "oferentes son los informados (numberOfTenderers o partes con rol de oferente); el "
        "catálogo electrónico no tiene competencia por proceso.",
    }


def validation_sample(records: list[dict], seed: int = 20261226, per_stratum: int = 30):
    """Muestra estratificada para validación humana: por grupo, por subcategoría y candidatos
    solo de texto. Las columnas de etiqueta quedan vacías: nunca se rellenan aquí."""
    import random

    rng = random.Random(seed)
    strata: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        if record["candidato_solo_texto"]:
            strata["candidato_solo_texto"].append(record)
            continue
        if record["alcance"] == "componente":
            strata["componente_tecnologico"].append(record)
            continue
        strata[f"grupo:{record['grupo']}"].append(record)
        for flag in record["banderas"]:
            strata[f"bandera:{flag}"].append(record)
        if record["revisar"]:
            strata["marcado_para_revision"].append(record)
    rows, seen = [], set()
    for name in sorted(strata):
        pool = sorted(strata[name], key=lambda r: r["ocid"])
        for record in rng.sample(pool, min(per_stratum, len(pool))):
            if record["ocid"] in seen:
                continue
            seen.add(record["ocid"])
            rows.append({
                "id_muestra": len(rows) + 1, "estrato": name,
                "tamano_del_estrato": len(pool), "ocid": record["ocid"],
                "anio": record["anio"], "entidad": record["entidad"],
                "titulo": record["titulo"], "descripcion": record["descripcion"],
                "cpc_evidencia": " ".join(record["cpc_evidencia"]),
                "categoria_asignada": record["categoria"] or "",
                "banderas": " ".join(record["banderas"]),
                "es_tecnologico_humano": "", "categoria_correcta_humana": "",
                "revisor": "", "fecha_revision": "", "nota": "",
            })  # fmt: skip
    return rows
