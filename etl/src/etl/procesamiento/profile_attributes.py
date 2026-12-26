"""Atributos ampliados del perfil corporativo desde las páginas capturadas (sin red).

Redes sociales oficiales (enlazadas desde el propio sitio verificado, sin botones de compartir),
certificaciones, año de fundación (JSON-LD `foundingDate` o frase explícita), provincias
mencionadas en páginas de sucursales o contacto y evidencia tecnológica. Cada valor guarda la URL
de la página de origen y un fragmento; una evidencia repetida en varias páginas cuenta una vez
por categoría. No se recopilan nombres ni contactos de personas.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date
from html import unescape
from pathlib import Path

from etl.fuentes.company_documents import CERTIFICATIONS, FOUNDING
from etl.procesamiento.technology_adoption import evidences, merge

VERSION = "atributos-v1"
SOCIAL = {
    "facebook": re.compile(r"https?://(?:www\.|m\.)?facebook\.com/(?!sharer|share|dialog|plugins|"
                           r"tr\b|login|groups/?$)([A-Za-z0-9.\-_/]{3,80})", re.I),
    "instagram": re.compile(r"https?://(?:www\.)?instagram\.com/(?!p/|explore|accounts)"
                            r"([A-Za-z0-9._]{2,40})", re.I),
    "linkedin": re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/(company|school)/"
                           r"([A-Za-z0-9\-_%]{2,80})", re.I),
    "x_twitter": re.compile(r"https?://(?:www\.)?(?:twitter|x)\.com/(?!intent|share|home|search)"
                            r"([A-Za-z0-9_]{2,30})", re.I),
    "youtube": re.compile(r"https?://(?:www\.)?youtube\.com/(?:c/|channel/|user/|@)"
                          r"([A-Za-z0-9\-_.]{2,80})", re.I),
    "tiktok": re.compile(r"https?://(?:www\.)?tiktok\.com/@([A-Za-z0-9._]{2,40})", re.I),
}  # fmt: skip
PROVINCES = [
    "Azuay", "Bolívar", "Cañar", "Carchi", "Chimborazo", "Cotopaxi", "El Oro", "Esmeraldas",
    "Galápagos", "Guayas", "Imbabura", "Loja", "Los Ríos", "Manabí", "Morona Santiago", "Napo",
    "Orellana", "Pastaza", "Pichincha", "Santa Elena", "Santo Domingo de los Tsáchilas",
    "Sucumbíos", "Tungurahua", "Zamora Chinchipe",
]  # fmt: skip
BRANCH_PAGE = re.compile(r"sucursal|agencia|oficina|ubicaci|locales|tiendas|contact|cobertura",
                         re.I)  # fmt: skip
_TAGS = re.compile(r"(?is)<(script|style|noscript|template)\b.*?</\1>")


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", _TAGS.sub(" ", html)))).strip()


def _json_ld(html: str) -> list[dict]:
    nodes = []
    for block in re.findall(r"(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>", html):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                nodes.append(node)
                stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
            elif isinstance(node, list):
                stack.extend(node)
    return nodes


# Una certificación cuenta si la empresa dice tenerla, no si ofrece consultoría o auditoría sobre
# ella; una fecha de fundación, si la frase habla de la empresa (nombre o primera persona).
CERT_CLAIM = re.compile(r"certificad[ao]s?|certificaci[oó]n|contamos con|obtuv|acreditad[ao]|"
                        r"cumplimos (con )?la norma|bajo (la )?norma|recertific", re.I)  # fmt: skip
CERT_OFFER = re.compile(r"consultor|asesor|implementaci[oó]n|auditor|capacitaci[oó]n|curso|"
                        r"formaci[oó]n|organismo de certificaci|certificamos|ayudamos",
                        re.I)  # fmt: skip
OWN_FOUNDING = re.compile(r"nuestra (empresa|historia|compa[ñn][ií]a)|somos|nacimos|nace|"
                          r"iniciamos|empezamos|comenzamos|fue fundada|fundamos", re.I)  # fmt: skip


def page_attributes(html: str, url: str, name_tokens: tuple[str, ...] = ()) -> dict:
    """Hallazgos de una página con su URL de origen."""
    found: dict = {"redes": {}, "certificaciones": {}, "fundacion": None, "provincias": set(),
                   "tecnologias": []}  # fmt: skip
    for network, pattern in SOCIAL.items():
        for match in pattern.finditer(html):
            link = match.group(0).split("?")[0].rstrip("/")
            found["redes"].setdefault(network, Counter())[link] += 1
    text = _text(html)
    for match in CERTIFICATIONS.finditer(text):
        value = (
            re.sub(r"\s+", " ", match.group(1)).upper().replace("ISO", "ISO ").replace("  ", " ")
        )
        start = max(0, match.start() - 80)
        before = text[start : match.start()]
        if not CERT_CLAIM.search(before) or CERT_OFFER.search(before):
            continue
        found["certificaciones"].setdefault(value.strip(), text[start : match.end() + 60].strip())
    for node in _json_ld(html):
        founding = str(node.get("foundingDate") or "")
        if re.match(r"(19|20)\d{2}", founding):
            found["fundacion"] = {"anio": int(founding[:4]), "fuente": url,
                                  "evidencia": f"JSON-LD foundingDate {founding}"}  # fmt: skip
            break
        for value in node.get("sameAs", []) if isinstance(node.get("sameAs"), list) else []:
            for network, pattern in SOCIAL.items():
                if isinstance(value, str) and pattern.match(value):
                    found["redes"].setdefault(network, Counter())[value.rstrip("/")] += 5
    if not found["fundacion"]:
        for match in FOUNDING.finditer(text):
            context = text[max(0, match.start() - 120) : match.end() + 40]
            own = OWN_FOUNDING.search(context) or any(
                t in context.lower() for t in name_tokens)  # fmt: skip
            if own and int(match.group(1)) <= date.today().year:
                found["fundacion"] = {"anio": int(match.group(1)), "fuente": url,
                                      "evidencia": context.strip()}  # fmt: skip
                break
    if BRANCH_PAGE.search(url):
        found["provincias"] = {p for p in PROVINCES if re.search(rf"\b{p}\b", text, re.I)}
    found["tecnologias"] = evidences(text, url)
    return found


def company_attributes(pages: list[dict], offers_by_activity: bool = False, name: str = "") -> dict:
    """Atributos consolidados de las páginas capturadas de una empresa."""
    from etl.common import normalizar

    generic = {"sa", "cia", "ltda", "sas", "del", "los", "ecuador", "corporacion", "compania",
               "grupo", "industrial", "comercial", "servicios"}  # fmt: skip
    name_tokens = tuple(w for w in normalizar(name).lower().split()
                        if len(w) >= 4 and w not in generic)  # fmt: skip
    networks: dict[str, Counter] = {}
    certifications: dict[str, dict] = {}
    founding, provinces, techs, sources = None, {}, [], 0
    bodies = []
    for page in pages:
        path = Path(page.get("path", "").replace("/var/lib/observatorio/datos", ".local/datos"))
        if not path.is_file():
            continue
        html = path.read_text(errors="replace")
        bodies.append((page["url"], html))
    for url, html in bodies:
        sources += 1
        found = page_attributes(html, url, name_tokens)
        for network, links in found["redes"].items():
            networks.setdefault(network, Counter()).update(links)
        for value, evidence in found["certificaciones"].items():
            certifications.setdefault(value, {"valor": value, "fuente": url, "evidencia": evidence})
        if found["fundacion"] and (
            founding is None or "JSON-LD" in found["fundacion"]["evidencia"]
        ):
            founding = founding if founding and "JSON-LD" in founding["evidencia"] else found[
                "fundacion"]  # fmt: skip
        for province in found["provincias"]:
            provinces.setdefault(province, url)
        techs.extend(found["tecnologias"])
    result = {"version": VERSION, "paginas_analizadas": sources}
    if networks:
        result["redes_sociales"] = {
            network: {"url": links.most_common(1)[0][0], "fuente": "enlace en el sitio verificado"}
            for network, links in sorted(networks.items())
        }
    if certifications:
        result["certificaciones"] = sorted(certifications.values(), key=lambda c: c["valor"])
    if founding:
        result["fundacion"] = founding
    if provinces:
        result["cobertura_provincias"] = [{"provincia": p, "fuente": u}
                                          for p, u in sorted(provinces.items())]  # fmt: skip
    merged = merge(techs, offers_by_activity)
    if merged:
        result["tecnologias"] = merged
    return result if sources else {}
