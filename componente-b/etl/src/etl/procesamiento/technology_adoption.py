"""Evidencia textual de presencia tecnológica en sitios y documentos corporativos (experimental).

Reglas reproducibles, sin modelos: un término de una categoría se clasifica por el verbo que lo
acompaña en una ventana de 80 caracteres antes:
- **ofrece**: la empresa vende o presta la tecnología («ofrecemos», «desarrollamos», «soluciones
  de», «somos expertos en», «partner»);
- **declara_usar**: dice emplearla en su operación («utilizamos», «implementamos», «contamos con»,
  «nuestra plataforma»); una tienda en línea propia cuenta como uso de comercio electrónico;
- **menciona**: el término aparece sin ninguno de esos contextos.
Es presencia declarada en la web de empresas con sitio verificado: no es adopción comprobada ni
representa a todas las empresas ecuatorianas.
"""

from __future__ import annotations

import re

CATEGORIES = {
    "inteligencia_artificial": r"inteligencia artificial|artificial intelligence|\bia generativa|"
    r"redes neuronales|deep learning|aprendizaje profundo|visi[oó]n (artificial|por computador)|"
    r"computer vision|procesamiento de lenguaje natural|chatbots?\b",
    "machine_learning": r"machine learning|aprendizaje autom[aá]tico|modelos predictivos",
    "ciencia_de_datos": r"ciencia de datos|data science|big data|anal[ií]tica de datos|"
    r"anal[ií]tica avanzada|data analytics|cient[ií]ficos? de datos",
    "business_intelligence": r"business intelligence|inteligencia de negocios|power ?bi\b|"
    r"\btableau\b|\bqlik|tableros? de control|cuadros? de mando",
    "computacion_en_la_nube": r"computaci[oó]n en la nube|cloud computing|servicios en la nube|"
    r"\ben la nube\b|\baws\b|microsoft azure|google cloud|\bsaas\b|\biaas\b",
    "ciberseguridad": r"ciberseguridad|cybersecurity|seguridad inform[aá]tica|"
    r"seguridad de la informaci[oó]n|ethical hacking|pentesting|iso ?27001",
    "comercio_electronico": r"comercio electr[oó]nico|e-?commerce|tienda (en l[ií]nea|online|"
    r"virtual)|compra(s)? en l[ií]nea|carrito de compras?|pago(s)? en l[ií]nea",
    "automatizacion": r"automatizaci[oó]n|\brpa\b|robotizaci[oó]n|internet de las cosas|\biot\b|"
    r"\bscada\b|\bplc\b",
    "desarrollo_de_software": r"desarrollo de software|software a la medida|f[aá]brica de "
    r"software|desarrollo de aplicaciones|aplicaciones m[oó]viles|desarrollo web|\berp\b",
    "transformacion_digital": r"transformaci[oó]n digital|digital transformation|digitalizaci[oó]n",
}
OFFERS = re.compile(
    r"(ofrecemos|brindamos|proveemos|desarrollamos|dise[ñn]amos|comercializamos|distribuimos|"
    r"implementamos para|servicios? de|soluciones? (de|en)|consultor[ií]a (de|en)|somos "
    r"(una empresa|expertos|especialistas|l[ií]deres)|expertos en|especialistas en|partner|"
    r"socio (tecnol[oó]gico|de negocios)|nuestros servicios|nuestras soluciones)",
    re.I,
)
USES = re.compile(
    r"(utilizamos|usamos|empleamos|contamos con|hemos implementado|implementamos|incorporamos|"
    r"adoptamos|aplicamos|nuestra plataforma|nuestro sistema|gracias a|mediante|a trav[eé]s de "
    r"nuestr)",
    re.I,
)
LEVELS = {"menciona": 1, "declara_usar": 2, "ofrece": 3}
WINDOW = 80


def evidences(text: str, source: str) -> list[dict]:
    """Evidencias por categoría (la de mayor nivel primero) de un texto con su fuente."""
    found: dict[str, dict] = {}
    clean = re.sub(r"\s+", " ", text or "")
    for category, pattern in CATEGORIES.items():
        for match in re.finditer(pattern, clean, re.I):
            before = clean[max(0, match.start() - WINDOW) : match.start()]
            level = "ofrece" if OFFERS.search(before) else (
                "declara_usar" if USES.search(before) else "menciona")  # fmt: skip
            current = found.get(category)
            if current is None or LEVELS[level] > LEVELS[current["nivel"]]:
                start = max(0, match.start() - 90)
                found[category] = {
                    "categoria": category, "nivel": level,
                    "confianza": {"ofrece": "media", "declara_usar": "media",
                                  "menciona": "baja"}[level],
                    "evidencia": clean[start : match.end() + 60].strip(), "fuente": source,
                }  # fmt: skip
            if level == "ofrece":
                break
    return list(found.values())


def merge(company_evidences: list[dict], offers_by_activity: bool = False) -> list[dict]:
    """Una evidencia por categoría (la de mayor nivel). Si la actividad registrada de la empresa
    es tecnológica (CIIU J62/J63) y además el sitio dice ofrecer, la confianza sube a alta."""
    best: dict[str, dict] = {}
    for item in company_evidences:
        current = best.get(item["categoria"])
        if current is None or LEVELS[item["nivel"]] > LEVELS[current["nivel"]]:
            best[item["categoria"]] = dict(item)
    for item in best.values():
        if offers_by_activity and item["nivel"] == "ofrece":
            item["confianza"] = "alta"
    return sorted(best.values(), key=lambda e: (-LEVELS[e["nivel"]], e["categoria"]))
