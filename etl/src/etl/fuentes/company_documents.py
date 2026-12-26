"""Documentos PDF públicos enlazados desde el sitio corporativo verificado (MB-25).

Solo se consideran PDF del mismo sitio (o subdominio) enlazados desde páginas ya capturadas: no se
adivinan rutas. Cada descarga respeta robots.txt, el intervalo por dominio y un límite de 25 MB;
el PDF se procesa en memoria y **no se guarda**: se conservan URL, SHA-256, número de páginas y los
hechos extraídos con su página y un fragmento breve de evidencia. Sin capa de texto, el documento
se marca `requiere_ocr` y no se procesa (no hay OCR instalado). El texto se extrae con pypdf; las
cifras de estados financieros se reconocen por línea («Total activos … 1.234.567,89»).
"""

from __future__ import annotations

import hashlib
import io
import re
import urllib.error
import urllib.request
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlparse

from etl.common import normalizar

MAX_BYTES = 25_000_000
MAX_PAGES = 120
MAX_PER_COMPANY = 8
SNIPPET = 160
_LINK = re.compile(r'<a\b[^>]*href=["\']([^"\'#]+?\.pdf(?:\?[^"\']*)?)["\'][^>]*>(.*?)</a>',
                   re.I | re.S)  # fmt: skip
# Orden = prioridad: los informes y estados financieros primero; lo legal solo aporta identidad.
TYPES = [
    ("estados_financieros", r"estados? financier|balance general|estado de situaci|niif"),
    ("informe_auditoria", r"auditor"),
    ("memoria_o_informe_anual", r"memoria|informe anual|annual report|informe de gesti|"
                                r"rendici[oó]n de cuentas|informe a (la junta|los accionistas)"),
    ("reporte_sostenibilidad", r"sostenib|sustentab|responsabilidad social|sustainability|gri"),
    ("prospecto_o_valores", r"prospecto|papel comercial|emisi[oó]n de obligaciones|"
                            r"calificaci[oó]n de riesgo|resoluci[oó]n.*scvs|scvs"),
    ("gobierno_corporativo", r"gobierno corporativo|c[oó]digo de [eé]tica|conducta"),
    ("certificacion", r"certific|iso[ _-]?\d{4,5}|basc|inen|haccp|bpm\b"),
    ("catalogo_o_brochure", r"cat[aá]logo|catalog|brochure|folleto|portafolio|presentaci[oó]n"),
    ("ficha_tecnica", r"ficha t[eé]cnica|ficha|datasheet|hoja t[eé]cnica|especificaci"),
    ("legal", r"privacidad|cookies|t[eé]rminos|condiciones|datos personales|aviso legal"),
]  # fmt: skip
CERTIFICATIONS = re.compile(
    r"\b(ISO\s?(?:9001|14001|45001|27001|22000|50001|17025|37001)|OHSAS\s?18001|BASC|"
    r"FSSC\s?22000|HACCP|BRCGS?|Rainforest Alliance|Fair ?Trade|GLOBAL ?G\.?A\.?P\.?|"
    r"Punto Verde|Sello INEN|B ?Corp)\b", re.I)  # fmt: skip
FINANCIAL = {
    "total_activos": r"total\s+(?:del\s+)?activos?",
    "total_pasivos": r"total\s+(?:del\s+)?pasivos?",
    "total_patrimonio": r"total\s+(?:del\s+)?patrimonio",
    "ingresos": r"(?:total\s+)?(?:ingresos\s+(?:de\s+actividades\s+)?ordinarios|ventas\s+netas)",
    "utilidad_neta": r"utilidad\s+neta(?:\s+del\s+ejercicio)?",
}
_AMOUNT = r"\(?-?\$?\s?\d{1,3}(?:[.,\s]\d{3})+(?:[.,]\d{1,2})?\)?"
FOUNDING = re.compile(r"\b(?:fundad[ao]s?|cread[ao]s?|constituid[ao]s?|desde)\s+(?:en\s+)?"
                      r"(?:el\s+(?:a[ñn]o\s+)?)?(19\d{2}|20[0-2]\d)\b", re.I)  # fmt: skip
EMPLOYEES = re.compile(r"\b(\d{1,3}(?:[.,]\d{3})*|\d+)\s+(colaboradores|empleados|trabajadores)",
                       re.I)  # fmt: skip


def document_type(url: str, label: str, first_page: str = "") -> str:
    text = normalizar(f"{label} {Path(urlparse(url).path).name} {first_page[:400]}").lower()
    text = text.replace("_", " ").replace("-", " ")
    return next((name for name, pattern in TYPES if re.search(pattern, text)), "otro")


def links_from_pages(pages: list[dict], site: str) -> dict[str, str]:
    """{url_pdf: texto_del_enlace} de las páginas capturadas, solo del mismo sitio."""
    site = site.removeprefix("www.")
    found: dict[str, str] = {}
    for page in pages:
        path = Path(page.get("path", "").replace("/var/lib/observatorio/datos", ".local/datos"))
        if not path.is_file():
            continue
        html = path.read_text(errors="replace")
        for href, label in _LINK.findall(html):
            url = urljoin(page["url"], unescape(href.strip()))
            host = (urlparse(url).hostname or "").removeprefix("www.")
            same_site = host == site or host.endswith("." + site)
            if urlparse(url).scheme in ("http", "https") and same_site:
                text = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", label))).strip()
                found.setdefault(url, text[:200])
    return found


def prioritized(links: dict[str, str]) -> list[tuple[str, str, str]]:
    """(url, etiqueta, tipo) en orden de valor, sin `otro`, hasta MAX_PER_COMPANY."""
    order = {name: i for i, (name, _) in enumerate(TYPES)}
    typed = [(url, label, document_type(url, label)) for url, label in links.items()]
    typed = [t for t in typed if t[2] != "otro"]
    return sorted(typed, key=lambda t: (order[t[2]], t[0]))[:MAX_PER_COMPANY]


def fetch_document(url: str, user_agent: str, opener=None) -> tuple[bytes, str]:
    """PDF en memoria (máximo MAX_BYTES). Lanza ValueError si no es PDF o es demasiado grande."""
    from etl.fuentes.company_profiles import SafeRedirect, ascii_url

    url = ascii_url(url)
    opener = opener or urllib.request.build_opener(SafeRedirect(urlparse(url).hostname or ""))
    request = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with opener.open(request, timeout=40) as response:
        declared = int(response.headers.get("Content-Length") or 0)
        if declared > MAX_BYTES:
            raise ValueError("documento_demasiado_grande")
        body = response.read(MAX_BYTES + 1)
        kind = response.headers.get("Content-Type", "")
    if len(body) > MAX_BYTES:
        raise ValueError("documento_demasiado_grande")
    if not body.startswith(b"%PDF"):
        raise ValueError("no_es_pdf")
    return body, kind


def _snippet(text: str, start: int, end: int) -> str:
    left = max(0, start - SNIPPET // 2)
    return re.sub(r"\s+", " ", text[left : end + SNIPPET // 2]).strip()[: SNIPPET + 40]


def _amount(token: str) -> float | None:
    raw = token.strip("()$ ").replace(" ", "")
    negative = token.strip().startswith("(") or raw.startswith("-")
    raw = raw.lstrip("-")
    if re.search(r"[.,]\d{1,2}$", raw):
        integer, decimals = raw[:-3] if raw[-3] in ".," else raw[:-2], raw[-2:].lstrip(".,")
    else:
        integer, decimals = raw, "0"
    digits = re.sub(r"[.,]", "", integer)
    if not digits.isdigit():
        return None
    value = float(f"{digits}.{decimals or 0}")
    return -value if negative else value


def extract_facts(pdf: bytes, ruc: str, razon_social: str) -> dict:
    """Hechos de un PDF con página y fragmento: identidad, año, certificaciones, fundación,
    colaboradores, cifras financieras y menciones tecnológicas (estas se clasifican aparte)."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf))
    pages = len(reader.pages)
    texts = []
    for page in reader.pages[:MAX_PAGES]:
        try:
            texts.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001  (un PDF mal formado no detiene el lote)
            texts.append("")
    characters = sum(len(t.strip()) for t in texts)
    result = {"paginas": pages, "paginas_leidas": len(texts), "caracteres": characters,
              "requiere_ocr": characters < 40 * max(1, min(pages, 3)), "hechos": []}  # fmt: skip
    if result["requiere_ocr"]:
        return result
    name = normalizar(razon_social)
    rucs_seen: set[str] = set()
    for number, text in enumerate(texts, start=1):
        for match in re.finditer(r"\b\d{13}\b", text):
            rucs_seen.add(match.group())
            if match.group() == ruc and not any(f["tipo"] == "ruc" for f in result["hechos"]):
                result["hechos"].append({"tipo": "ruc", "valor": ruc, "pagina": number,
                                         "evidencia": _snippet(text, *match.span())})  # fmt: skip
        if (
            name
            and len(name.split()) >= 2
            and name in normalizar(text)
            and not any(f["tipo"] == "razon_social" for f in result["hechos"])
        ):
            result["hechos"].append({"tipo": "razon_social", "valor": razon_social,
                                     "pagina": number, "evidencia": razon_social})  # fmt: skip
        for match in CERTIFICATIONS.finditer(text):
            value = re.sub(r"\s+", " ", match.group(1)).upper().replace("ISO", "ISO ").replace(
                "  ", " ")  # fmt: skip
            if not any(f["tipo"] == "certificacion" and f["valor"] == value
                       for f in result["hechos"]):  # fmt: skip
                result["hechos"].append({"tipo": "certificacion", "valor": value.strip(),
                                         "pagina": number,
                                         "evidencia": _snippet(text, *match.span())})  # fmt: skip
        for match in FOUNDING.finditer(text):
            if not any(f["tipo"] == "fundacion" for f in result["hechos"]):
                result["hechos"].append({"tipo": "fundacion", "valor": int(match.group(1)),
                                         "pagina": number,
                                         "evidencia": _snippet(text, *match.span())})  # fmt: skip
        for match in EMPLOYEES.finditer(text):
            value = int(re.sub(r"[.,]", "", match.group(1)))
            if 5 <= value <= 200_000 and not any(f["tipo"] == "colaboradores"
                                                 for f in result["hechos"]):  # fmt: skip
                result["hechos"].append({"tipo": "colaboradores", "valor": value,
                                         "pagina": number,
                                         "evidencia": _snippet(text, *match.span())})  # fmt: skip
        for line in text.splitlines():
            low = normalizar(line).lower()
            for key, pattern in FINANCIAL.items():
                if re.match(rf"\s*{pattern}\b", low) and not any(
                    f["tipo"] == key for f in result["hechos"]
                ):
                    amounts = re.findall(_AMOUNT, line)
                    value = _amount(amounts[0]) if amounts else None
                    if value is not None and abs(value) >= 1000:
                        result["hechos"].append({"tipo": key, "valor": value, "pagina": number,
                                                 "evidencia": line.strip()[:200]})  # fmt: skip
    years = [int(y) for y in re.findall(r"\b(20[0-2]\d)\b", " ".join(texts[:2]))]
    result["anio_probable"] = max(set(years), key=years.count) if years else None
    result["otros_ruc"] = sorted(rucs_seen - {ruc})[:5]
    result["texto_para_clasificar"] = texts  # solo en memoria; no se persiste
    return result


def document_record(company: dict, url: str, label: str, kind: str, pdf: bytes,
                    facts: dict) -> dict:  # fmt: skip
    """Fila para `registro_empresa_fuente` (fuente documento_web), sin el texto del documento."""
    identity = next((f["tipo"] for f in facts["hechos"] if f["tipo"] in ("ruc", "razon_social")),
                    None)  # fmt: skip
    digest = hashlib.sha256(pdf).hexdigest()
    data = {
        "url": url, "titulo": label or Path(urlparse(url).path).name, "tipo": kind,
        "paginas": facts["paginas"], "requiere_ocr": facts["requiere_ocr"],
        "anio_probable": facts.get("anio_probable"), "identidad_en_documento": identity,
        "otros_ruc": facts.get("otros_ruc", []),
        "hechos": [f for f in facts["hechos"] if f["tipo"] not in ("ruc", "razon_social")],
        "bytes": len(pdf),
    }  # fmt: skip
    return {
        "fuente": "documento_web",
        "clave": hashlib.sha256(f"{company['expediente']}|{url}".encode()).hexdigest(),
        "expediente": int(company["expediente"]), "ruc": company["ruc_referencia"],
        "periodo": str(data["anio_probable"]) if data["anio_probable"] else None,
        "datos": data, "archivo_origen": url, "archivo_sha256": digest,
    }  # fmt: skip
