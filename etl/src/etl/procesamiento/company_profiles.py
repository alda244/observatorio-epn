"""Extract Company Profile fields from captured HTML; never invent a missing field.

Evidencia, en orden de confianza (cada campo final recuerda cual se usó):
1. JSON-LD `<script type="application/ld+json">` con `@type` Organization/
   Corporation/LocalBusiness: texto que la propia empresa publica para ser
   leido por maquinas, la fuente mas confiable.
2. Metaetiquetas `og:*`/`description`/`<title>`.
3. Secciones de texto visible cuyo encabezado dice literalmente "Misión",
   "Visión", "Productos" o "Servicios" -- heurística, puede no encontrar
   nada; un campo sin evidencia queda en `None`, nunca se completa a ciegas.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

from etl.common import normalizar, sha256_bytes, tokens_distintivos

_LONG_TEXT_FIELDS = (
    "descripcion",
    "mision",
    "vision",
    "historia",
    "valores",
    "productos",
    "servicios",
)
# Categorías de página (asignadas al rastrear) más fiables para cada campo.
_PAGE_AFFINITY = {
    "mision": ("mision_vision",),
    "vision": ("mision_vision",),
    "valores": ("mision_vision",),
    "historia": ("historia", "nosotros"),
    "productos": ("productos",),
    "servicios": ("servicios",),
    "ubicacion": ("contacto",),
    "telefono": ("contacto",),
    "correo_corporativo": ("contacto",),
}
PROFILE_FIELDS = (
    "nombre_comercial",
    "logo",
    "descripcion",
    "mision",
    "vision",
    "historia",
    "valores",
    "productos",
    "servicios",
    "ubicacion",
    "correo_corporativo",
    "telefono",
)


_BOILERPLATE = re.compile(
    r"©|\bcopyright\b|todos los derechos|derechos reservados|\bcookies?\b|"
    r"pol[ií]tica de privacidad|t[eé]rminos y condiciones|\benglish\b|\bespa[nñ]ol\b|"
    r"developed by|desarrollado por",
    re.I,
)


def _boilerplate(value: str) -> bool:
    """Pie de página, avisos legales o selector de idioma tomados como texto corporativo."""
    return bool(_BOILERPLATE.search(value))


_PLACEHOLDER = re.compile(
    r"this is the homepage|you are currently here|lorem ipsum|sample page|"
    r"just another wordpress|p[aá]gina de ejemplo|coming soon|under construction|"
    r"en construcci[oó]n|pr[oó]ximamente",
    re.I,
)
_NAV_LABELS = re.compile(
    r"\b(inicio|home|nosotros|qui[eé]nes somos|nuestra empresa|misi[oó]n|visi[oó]n|"
    r"certificaciones|pol[ií]tica[s]?|servicios|productos|contacto|cont[aá]ctanos|blog|"
    r"noticias|galer[ií]a|clientes|proyectos|trabaja con nosotros)\b",
    re.I,
)
_SENTENCE_FIELDS = ("descripcion", "mision", "vision", "historia", "valores")


def rejected_text(field: str, value: str) -> str | None:
    """Motivo por el que un texto extraído no es contenido corporativo, o None.

    Rechaza textos de relleno de plantillas, menús de navegación (cuatro o más etiquetas y
    ninguna oración) y fragmentos de menos de cuatro palabras en campos que deben ser frases."""
    if field not in _LONG_TEXT_FIELDS:
        return None
    if _PLACEHOLDER.search(value):
        return "texto_de_plantilla"
    labels = {m.group(1).lower() for m in _NAV_LABELS.finditer(value)}
    if len(labels) >= 4 and "." not in value[:300]:
        return "menu_de_navegacion"
    if field in _SENTENCE_FIELDS and len(value.split()) < 4:
        return "fragmento"
    return None


def _navigation_description(value: str) -> bool:
    return bool(
        re.search(
            r"\b(?:alternar men[uú]|toggle menu|skip to content|saltar al contenido)\b", value, re.I
        )
    )


def _generic_name(value: str) -> bool:
    return normalizar(value).casefold() in {
        "home",
        "inicio",
        "index",
        "ecommerce",
        "mi sitio",
        "pagina principal",
        "bienvenidos",
        "website",
        "wordpress",
    }


def merge_previous_profile(current: dict, previous: dict | None) -> dict:
    """Keep earlier evidence only for the exact same company and verified domain."""
    result = dict(current)
    if previous and previous["ruc_referencia"] != current["ruc_referencia"]:
        raise ValueError("RUC del perfil no coincide con la identidad persistida")
    if previous and previous.get("dominio") == current["dominio"]:
        retained = False
        for name in PROFILE_FIELDS:
            if (
                not result.get(name)
                and previous.get(name)
                and not (name == "descripcion" and _navigation_description(previous[name]))
                and not (name == "nombre_comercial" and _generic_name(previous[name]))
                and not (name in _LONG_TEXT_FIELDS and _boilerplate(previous[name]))
                and not rejected_text(name, previous[name])
            ):
                result[name] = previous[name]
                result[f"{name}_fuente"] = previous.get(f"{name}_fuente")
                retained = True
        if retained:
            pages = previous.get("paginas_usadas") or []
            result["paginas_usadas"] = list(
                {
                    (p["url"], p.get("sha256")): p for p in [*pages, *result["paginas_usadas"]]
                }.values()
            )
        result["estado_verificacion"] = (
            "completo"
            if all(
                result.get(name)
                for name in (
                    "nombre_comercial",
                    "descripcion",
                    "mision",
                    "vision",
                    "productos",
                    "servicios",
                )
            )
            else "parcial"
            if any(result.get(name) for name in PROFILE_FIELDS)
            else "sin_evidencia"
        )
    result.pop("content_sha256", None)
    result["content_sha256"] = sha256_bytes(
        json.dumps(result, sort_keys=True, default=str).encode()
    )
    return result


_ORGANIZATION_TYPES = {"organization", "corporation", "localbusiness"}
_SKIP_TEXT_TAGS = {"script", "style", "noscript", "template"}
_SECTION_LABELS = {
    "mision": r"misi[oó]n|prop[oó]sito(?:s)?",
    "vision": r"visi[oó]n|hacia d[oó]nde vamos",
    "historia": r"nuestra historia|historia de (?:la empresa|nuestra empresa)|historia|trayectoria",
    "valores": r"nuestros valores|valores corporativos|valores institucionales|valores",
    "productos": r"productos|soluciones",
    "servicios": r"servicios|lo que hacemos",
}


@dataclass
class FieldEvidence:
    value: str | None = None
    source: str | None = None  # "json_ld" | "meta" | "heading_section" | None


@dataclass
class CompanyProfileFields:
    nombre_comercial: FieldEvidence = field(default_factory=FieldEvidence)
    logo: FieldEvidence = field(default_factory=FieldEvidence)
    descripcion: FieldEvidence = field(default_factory=FieldEvidence)
    mision: FieldEvidence = field(default_factory=FieldEvidence)
    vision: FieldEvidence = field(default_factory=FieldEvidence)
    historia: FieldEvidence = field(default_factory=FieldEvidence)
    valores: FieldEvidence = field(default_factory=FieldEvidence)
    productos: FieldEvidence = field(default_factory=FieldEvidence)
    servicios: FieldEvidence = field(default_factory=FieldEvidence)
    sitio_web: FieldEvidence = field(default_factory=FieldEvidence)
    ubicacion: FieldEvidence = field(default_factory=FieldEvidence)
    correo_corporativo: FieldEvidence = field(default_factory=FieldEvidence)
    telefono: FieldEvidence = field(default_factory=FieldEvidence)


class _HtmlExtractor(HTMLParser):
    """Collects title, meta tags, JSON-LD blocks, favicon href and flat visible text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: str | None = None
        self.meta: dict[str, str] = {}
        self.json_ld: list[dict] = []
        self.icon_href: str | None = None
        self.logo_src: str | None = None
        self.email: str | None = None
        self.phone: str | None = None
        self.text_parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self._anchor: list | None = None
        self._in_title = False
        self._script_ld_buffer: list[str] | None = None
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_d = dict(attrs)
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.text_parts.append("\n")
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = attrs_d.get("name") or attrs_d.get("property")
            content = attrs_d.get("content")
            if name and content:
                self.meta[name.strip().lower()] = content
        elif tag == "link" and (attrs_d.get("rel") or "").lower() in (
            "icon",
            "shortcut icon",
            "apple-touch-icon",
        ):
            self.icon_href = attrs_d.get("href")
        elif tag == "script" and (attrs_d.get("type") or "").lower() == "application/ld+json":
            self._script_ld_buffer = []
        elif tag == "a":
            href = attrs_d.get("href") or ""
            if href and not href.lower().startswith(("mailto:", "tel:", "javascript:", "#")):
                self._anchor = [href, []]
            if href.lower().startswith("mailto:"):
                self.email = self.email or href[7:].split("?", 1)[0]
            elif href.lower().startswith("tel:"):
                self.phone = self.phone or href[4:]
        elif tag == "img" and re.search(
            r"\blogo\b", " ".join(attrs_d.get(key) or "" for key in ("alt", "class", "id")), re.I
        ):
            self.logo_src = self.logo_src or next(
                (
                    attrs_d[key]
                    for key in ("data-src", "data-lazy-src", "src")
                    if attrs_d.get(key) and not attrs_d[key].startswith("data:")
                ),
                None,
            )
        elif tag in _SKIP_TEXT_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._anchor is not None:
            self.links.append((self._anchor[0], " ".join("".join(self._anchor[1]).split())))
            self._anchor = None
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._script_ld_buffer is not None:
            text = "".join(self._script_ld_buffer).strip()
            self._script_ld_buffer = None
            try:
                data = json.loads(text)
            except (json.JSONDecodeError, ValueError):
                return
            self.json_ld.extend(data if isinstance(data, list) else [data])
        elif tag in _SKIP_TEXT_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in ("p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "br"):
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._anchor is not None and self._skip_depth == 0:
            self._anchor[1].append(data)
        if self._in_title:
            self.title = (self.title or "") + data
        if self._script_ld_buffer is not None:
            self._script_ld_buffer.append(data)
        elif self._skip_depth == 0:
            self.text_parts.append(data)

    @property
    def visible_text(self) -> str:
        return re.sub(r"[ \t]+", " ", re.sub(r"\n{2,}", "\n", "".join(self.text_parts))).strip()


def _organization_node(json_ld: list[dict]) -> dict | None:
    for entry in json_ld:
        if not isinstance(entry, dict):
            continue
        node_type = entry.get("@type")
        types = (
            {node_type.lower()}
            if isinstance(node_type, str)
            else {str(t).lower() for t in (node_type or [])}
        )
        if types & _ORGANIZATION_TYPES:
            return entry
        graph = entry.get("@graph")
        if isinstance(graph, list):
            nested = _organization_node(graph)
            if nested:
                return nested
    return None


def _address_text(address: object) -> str | None:
    if isinstance(address, str):
        return address.strip() or None
    if isinstance(address, dict):
        parts = [
            address.get(key)
            for key in ("streetAddress", "addressLocality", "addressRegion", "addressCountry")
        ]
        text = ", ".join(str(p) for p in parts if p)
        return text if re.search(r"[a-zA-Z]{3}", text) else None
    return None


def _section_after_label(text: str, pattern: str) -> str | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    heading = re.compile(rf"^(?:{pattern})\s*[:\-]?\s*$", re.IGNORECASE)
    any_heading = re.compile(
        r"^(?:misi[oó]n|visi[oó]n|productos|servicios|nosotros|contacto|historia|"
        r"valores|nuestros valores|nuestra historia)\s*[:\-]?\s*$",
        re.IGNORECASE,
    )
    navigation = re.compile(
        r"©|\bcopyright\b|todos los derechos|derechos reservados|\benglish\b|\bcookies?\b|"
        r"\b(?:desactivado|contactos?|cont[aá]ctanos|qui[eé]nes somos|noticias|blog|"
        r"privacidad|footer|suscríbete|promociones|sugerencias|instagram|"
        r"inicio|home|nuestras marcas)\b",
        re.I,
    )
    for index, line in enumerate(lines):
        if heading.fullmatch(line):
            section = []
            for following in lines[index + 1 :]:
                if any_heading.fullmatch(following):
                    break
                prefix = navigation.split(following, maxsplit=1)[0].strip()
                if prefix:
                    section.append(prefix)
                if prefix != following:
                    break
            candidate = " ".join(" ".join(section).split())[:500].strip()
            if len(candidate.split()) >= 4:
                return candidate
        inline = re.match(rf"^(?:{pattern})\s*[:\-]\s*(.+)$", line, re.IGNORECASE)
        if inline:
            candidate = navigation.split(inline.group(1), maxsplit=1)[0].strip()[:500]
            if len(candidate.split()) >= 4:
                return candidate
    return None


def extract_links(html: bytes, *, page_url: str) -> list[tuple[str, str]]:
    """Enlaces `<a href>` reales de la página como (URL absoluta sin fragmento, texto visible)."""
    parser = _HtmlExtractor()
    parser.feed(html.decode("utf-8", errors="replace"))
    links = []
    for href, label in parser.links:
        try:
            absolute = urljoin(page_url, href.strip()).split("#", 1)[0]
        except ValueError:  # p. ej. shortcodes de WordPress como https://[extra_menu_list ...]
            continue
        if absolute:
            links.append((absolute, label))
    return links


def extract_fields(html: bytes, *, page_url: str) -> CompanyProfileFields:
    parser = _HtmlExtractor()
    parser.feed(html.decode("utf-8", errors="replace"))
    fields = CompanyProfileFields()
    organization = _organization_node(parser.json_ld)

    def set_field(attr: str, value: object, source: str) -> None:
        current: FieldEvidence = getattr(fields, attr)
        if current.value is None and value:
            clean = str(value).strip()
            if attr == "correo_corporativo":
                clean = clean.removeprefix("mailto:").strip()
                if not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[a-zA-Z]{2,}", clean):
                    return
            if attr == "telefono" and not re.fullmatch(r"[+()\d .-]{7,30}", clean):
                return
            if attr == "logo":
                clean = urljoin(page_url, clean)
                if not clean.startswith("https://"):
                    return
            if attr == "nombre_comercial":
                clean = re.sub(r"^(home|inicio)\s*[|–-]\s*", "", clean, flags=re.I)
                clean = re.split(r"\s+[|–—-]\s+", clean)[0]
                if _generic_name(clean):
                    return
            if attr == "descripcion" and _navigation_description(clean):
                return
            if attr in _LONG_TEXT_FIELDS and (_boilerplate(clean) or rejected_text(attr, clean)):
                return
            if (
                attr == "descripcion"
                and source == "meta"
                and (
                    len(clean.split()) < 7
                    or re.search(
                        r"\b(navidad|black friday|ofertas del mes|obtén|descubre nuestros)\b",
                        clean,
                        re.I,
                    )
                )
            ):
                return
            if clean:
                setattr(fields, attr, FieldEvidence(value=clean, source=source))

    if organization:
        set_field("nombre_comercial", organization.get("name"), "json_ld")
        logo = organization.get("logo")
        set_field("logo", logo.get("url") if isinstance(logo, dict) else logo, "json_ld")
        set_field("descripcion", organization.get("description"), "json_ld")
        set_field("sitio_web", organization.get("url"), "json_ld")
        set_field("ubicacion", _address_text(organization.get("address")), "json_ld")
        set_field("correo_corporativo", organization.get("email"), "json_ld")
        set_field("telefono", organization.get("telephone"), "json_ld")

    if re.search(r"(?:logo|marca)", parser.meta.get("og:image", ""), re.I):
        set_field("logo", urljoin(page_url, parser.meta["og:image"]), "meta")
    set_field("nombre_comercial", parser.meta.get("og:site_name"), "meta")
    set_field("nombre_comercial", parser.meta.get("og:title"), "meta")
    set_field("nombre_comercial", parser.title, "meta")
    set_field("descripcion", parser.meta.get("og:description"), "meta")
    set_field("descripcion", parser.meta.get("description"), "meta")
    set_field("sitio_web", parser.meta.get("og:url"), "meta")
    set_field("logo", parser.logo_src, "image_logo")
    set_field("correo_corporativo", parser.email, "contact_link")
    set_field("telefono", parser.phone, "contact_link")

    text = parser.visible_text
    set_field(
        "descripcion",
        _section_after_label(text, r"qui[eé]nes somos|nosotros|nuestra empresa"),
        "heading_section",
    )
    set_field("mision", _section_after_label(text, _SECTION_LABELS["mision"]), "heading_section")
    set_field("vision", _section_after_label(text, _SECTION_LABELS["vision"]), "heading_section")
    set_field(
        "historia", _section_after_label(text, _SECTION_LABELS["historia"]), "heading_section"
    )
    set_field("valores", _section_after_label(text, _SECTION_LABELS["valores"]), "heading_section")
    set_field(
        "productos", _section_after_label(text, _SECTION_LABELS["productos"]), "heading_section"
    )
    set_field(
        "servicios", _section_after_label(text, _SECTION_LABELS["servicios"]), "heading_section"
    )
    return fields


def consolidate_profile(
    expediente: int, ruc_referencia: str, nombre: str, dominio: str, captures: list[dict]
) -> dict:
    """Merge per-page extractions into one profile; first non-empty evidence per field wins."""
    merged = CompanyProfileFields()
    extractions = []
    for capture in captures:
        path = capture.get("path")
        if capture.get("status") != 200 or not path:
            continue
        html = Path(path).read_bytes()
        if sha256_bytes(html) != capture.get("sha256"):
            raise ValueError("La captura no coincide con su SHA-256 registrado")
        extractions.append((capture, extract_fields(html, page_url=capture["url"])))
    fields_by_page: dict[int, list[str]] = {}
    for attr in vars(merged):
        # Una página dedicada a la categoría del campo prevalece sobre la primera que lo traiga
        # (p. ej. "valores" de la página de valores y no de un menú de la portada).
        preferred = _PAGE_AFFINITY.get(attr, ())
        ordered = sorted(
            range(len(extractions)),
            key=lambda i: extractions[i][0].get("categoria") not in preferred,
        )
        for index in ordered:
            incoming: FieldEvidence = getattr(extractions[index][1], attr)
            if incoming.value is not None:
                setattr(merged, attr, incoming)
                fields_by_page.setdefault(index, []).append(attr)
                break
    pages_used = [
        {
            "url": capture["url"],
            "sha256": capture.get("sha256"),
            "fecha_captura": capture.get("fecha_captura"),
            "campos": fields_by_page.get(index, []),
        }
        for index, (capture, _) in enumerate(extractions)
        if index in fields_by_page or index == 0
    ]
    record = {
        "expediente": expediente,
        "ruc_referencia": ruc_referencia,
        "nombre": nombre,
        "dominio": dominio,
        "sitio_web": f"https://{dominio}/",
    }
    for attr in PROFILE_FIELDS:
        evidence: FieldEvidence = getattr(merged, attr)
        record[attr] = evidence.value
        record[f"{attr}_fuente"] = evidence.source
    record["paginas_usadas"] = pages_used
    record["estado_verificacion"] = (
        "completo"
        if all(
            record[attr] is not None
            for attr in (
                "nombre_comercial",
                "descripcion",
                "mision",
                "vision",
                "productos",
                "servicios",
            )
        )
        else "parcial"
        if any(record[attr] is not None for attr in PROFILE_FIELDS)
        else "sin_evidencia"
    )
    record["content_sha256"] = sha256_bytes(
        json.dumps(record, sort_keys=True, default=str).encode()
    )
    return record


def evaluate_quality(
    discovery_rows: list[dict], captures: list[dict], profiles: list[dict]
) -> dict:
    """Summarize pilot coverage without presenting evidence-based discovery as accuracy."""
    domain_states = Counter(
        row.get("estado_descubrimiento") or "sin_estado" for row in discovery_rows
    )
    rejection_reasons = Counter(
        (row.get("evidencia") or "sin_motivo").split("|")[0]
        for row in discovery_rows
        if row.get("estado_descubrimiento") != "verificado"
    )
    http_statuses = Counter(
        str(page.get("status", "sin_estado"))
        for capture in captures
        for page in capture.get("paginas", [])
    )
    field_names = tuple(name for name in PROFILE_FIELDS)
    by_company = {str(p.get("expediente")): p for p in profiles}
    categories = {}
    for category in sorted(
        {r.get("categoria_referencia") or "sin_categoria" for r in discovery_rows}
    ):
        members = [
            r
            for r in discovery_rows
            if (r.get("categoria_referencia") or "sin_categoria") == category
        ]
        selected = [
            by_company[str(r.get("expediente"))]
            for r in members
            if str(r.get("expediente")) in by_company
        ]
        categories[category] = {
            "universo": len(members),
            "dominios": dict(Counter(r.get("estado_descubrimiento") for r in members)),
            "perfiles": len(selected),
            "sitios_oficiales_verificados": sum(
                r.get("estado_descubrimiento") == "verificado" for r in members
            ),
            "actividad_economica_sri_con_evidencia": sum(
                bool(r.get("actividad_economica_sri")) for r in members
            ),
            "identidad_por_evidencia": dict(
                Counter(
                    (r.get("evidencia") or "sin_motivo").split("|")[0]
                    for r in members
                    if r.get("estado_descubrimiento") == "verificado"
                )
            ),
            "campos": {
                name: {
                    "con_evidencia": sum(bool(p.get(name)) for p in selected),
                    "denominador_cohorte": len(members),
                    "denominador_perfiles": len(selected),
                    "precision_independiente": None,
                }
                for name in field_names
            },
        }
    return {
        "universo": len(discovery_rows),
        "por_categoria": categories,
        "dominios": dict(domain_states),
        "motivos_no_verificados": dict(rejection_reasons),
        "capturas_http": dict(http_statuses),
        "perfiles": {
            "empresas": len(profiles),
            "estado": dict(Counter(p.get("estado_verificacion", "sin_estado") for p in profiles)),
            "campos_con_evidencia": {
                field: sum(bool(profile.get(field)) for profile in profiles)
                for field in field_names
            },
        },
        "validacion_identidad": {
            "ruc_en_pagina": sum(
                "ruc_en_pagina" in (row.get("evidencia") or "") for row in discovery_rows
            ),
            "dominio_documentado_y_marca_en_pagina": sum(
                row.get("estado_descubrimiento") == "verificado"
                and (row.get("evidencia") or "").startswith(
                    ("nombre_comercial", "marca_documentada")
                )
                for row in discovery_rows
            ),
            "precision_independiente": None,
            "nota": (
                "La precision requiere revisar identidad por RUC/razon social "
                "de forma independiente."
            ),
        },
    }


# Grupo de causa y si el dato existente permite recuperarlo sin buscar nuevas fuentes.
_CAUSE_GROUPS = (
    ("sin_fuente_documentada", "sin_fuente_documentada", "requiere_nueva_fuente"),
    ("sin_candidatos", "fuente_sin_dominio_valido", "requiere_revision_de_fuentes"),
    ("robots_no_disponible:dns", "dominio_no_resuelve", "no_recuperable_dominio_inexistente"),
    ("robots_no_disponible", "robots_no_accesible", "reintentable"),
    ("varios_dominios_verificados", "varios_dominios_verificados", "requiere_revision_de_grupo"),
    ("url_historica", "url_historica_sin_permiso", "requiere_condiciones_de_acceso"),
    ("bloqueado_por_robots", "bloqueado_por_robots", "no_recuperable_por_politica"),
    ("terminos_pendientes", "condiciones_restrictivas", "no_recuperable_por_politica"),
    ("ruc_distinto_en_pagina", "ruc_contradictorio", "no_recuperable_sin_revision"),
    ("token_parcial_en_pagina", "identidad_parcial", "recuperable_con_paginas_interiores"),
    ("sin_coincidencia", "sitio_sin_coincidencia", "recuperable_con_paginas_interiores"),
    ("sin_contenido", "sitio_sin_contenido", "reintentable"),
    ("dominio_compartido", "dominio_compartido_o_multiple", "requiere_revision_de_grupo"),
    ("varios_dominios", "dominio_compartido_o_multiple", "requiere_revision_de_grupo"),
    (
        "dominios_declarados",
        "dominio_declarado_sin_verificar",
        "recuperable_con_paginas_interiores",
    ),
    ("vinculo_no_corroborado", "vinculo_no_corroborado", "requiere_revision_de_grupo"),
)


def cause_group(row: dict) -> tuple[str, str]:
    """(grupo de causa, recuperabilidad) de una fila de descubrimiento, sin inferir más allá."""
    if row.get("estado_descubrimiento") == "verificado":
        return "verificado", "no_aplica"
    evidence = (row.get("evidencia") or "sin_motivo").split("|")[0]
    for prefix, group, recoverability in _CAUSE_GROUPS:
        if evidence.startswith(prefix):
            return group, recoverability
    if re.match(r"error:HTTP Error 30[1-8]", evidence):
        return "redireccion_entre_sitios", "recuperable_con_redireccion_controlada"
    if evidence.startswith(("error:", "http_")):
        return "error_de_acceso", "reintentable"
    return "otra:" + evidence[:40], "sin_clasificar"


def coverage_audit(discovery_rows: list[dict], divisions: dict[str, str]) -> dict:
    """Cobertura por división CIIU (letra y dos dígitos) con las causas reales de ausencia."""
    totals: dict[str, dict] = {}
    causes: Counter = Counter()
    for row in discovery_rows:
        division = divisions.get(str(row.get("expediente")), "sin_ciiu")
        group, recoverability = cause_group(row)
        causes[(group, recoverability)] += 1
        entry = totals.setdefault(division, {"universo": 0, "verificadas": 0, "causas": Counter()})
        entry["universo"] += 1
        entry["verificadas"] += group == "verificado"
        if group != "verificado":
            entry["causas"][group] += 1
    return {
        "por_division_ciiu": {
            division: {
                "universo": entry["universo"],
                "verificadas": entry["verificadas"],
                "porcentaje_verificado": round(100 * entry["verificadas"] / entry["universo"], 2),
                "causas": dict(entry["causas"].most_common()),
            }
            for division, entry in sorted(totals.items())
        },
        "causas_de_ausencia": [
            {"causa": group, "recuperabilidad": recoverability, "empresas": count}
            for (group, recoverability), count in causes.most_common()
            if group != "verificado"
        ],
    }


def identity_surface(body: bytes) -> str:
    """Texto con que la página se nombra a sí misma: título, `og:site_name` y primer encabezado."""
    from html import unescape

    html = body.decode("utf-8", errors="replace")
    found = re.findall(r"(?is)<title[^>]*>(.*?)</title>", html)[:1]
    found += re.findall(
        r'(?is)<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']*)', html
    )[:1]
    found += re.findall(r"(?is)<h1[^>]*>(.*?)</h1>", html)[:1]
    return unescape(re.sub(r"<[^>]*>", " ", " ".join(found)))


def identity_mechanism(row: dict) -> str:
    """Mecanismo con que se aceptó la identidad: RUC, razón social, nombre comercial o marca."""
    evidence = (row.get("evidencia") or "").split("|")[0]
    interior = "interior" if "_interior" in evidence else "portada"
    for key, label in (
        ("ruc_en_pagina", "ruc"),
        ("razon_social_en_pagina", "razon_social"),
        ("nombre_comercial_sri_en_pagina", "nombre_comercial_sri"),
        ("nombre_comercial_en_pagina", "nombre_comercial"),
        ("marca_documentada_en_pagina", "marca_documentada"),
        ("todos_los_tokens_en_pagina", "todos_los_tokens"),
        ("nombre_distintivo_en_titulo", "nombre_distintivo_en_titulo"),
    ):
        if evidence.startswith(key):
            return f"{label}:{interior}"
    return "otro:" + evidence[:30]


CENSUS_MAX = 12
LEVELS = ("confirmada_en_pagina", "autoidentificada", "solo_mencion")


def evidence_level(signals: dict) -> str:
    """Qué tan fuerte es la evidencia de una verificada en sus páginas capturadas."""
    if signals["ruc_en_paginas"] or signals["razon_social_en_paginas"]:
        return LEVELS[0]
    return LEVELS[1] if signals["se_nombra_a_si_misma"] else LEVELS[2]


def identity_levels(discovery_rows: list[dict], captures: list[dict]) -> dict[str, dict]:
    """Señales y nivel de evidencia de cada verificada, por expediente."""
    by_company = {str(c["expediente"]): c for c in captures}
    result = {}
    for row in discovery_rows:
        if row.get("estado_descubrimiento") != "verificado":
            continue
        capture = by_company.get(str(row["expediente"]))
        signals = page_identity_signals(
            row["ruc_referencia"],
            row["nombre"],
            capture["paginas"] if capture else [],
            row.get("nombre_comercial_sri", ""),
            row.get("dominio_descubierto", ""),
        )
        result[str(row["expediente"])] = signals | {"nivel": evidence_level(signals)}
    return result


def identity_sample(
    discovery_rows: list[dict], *, size: int, seed: str, levels: dict[str, dict] | None = None
) -> list[dict]:
    """Muestra reproducible de verificadas, estratificada por mecanismo y nivel de evidencia.

    Los estratos de hasta `CENSUS_MAX` empresas se revisan completos (los más débiles incluidos).
    El resto de la muestra se reparte en proporción al tamaño del estrato, con al menos dos casos.
    Dentro de cada estrato se ordena por SHA-256(semilla|expediente), de modo que no depende del
    orden de entrada. Cada fila lleva su probabilidad de selección y su peso (1/probabilidad)."""
    import hashlib

    levels = levels or {}
    verified = [r for r in discovery_rows if r.get("estado_descubrimiento") == "verificado"]
    strata: dict[str, list[dict]] = {}
    for row in verified:
        mechanism = identity_mechanism(row).split(":")[0]
        level = levels.get(str(row["expediente"]), {}).get("nivel", "sin_medir")
        strata.setdefault(f"{mechanism}|{level}", []).append(row)
    if not strata or size <= 0:
        return []
    ranked = {
        key: sorted(
            rows, key=lambda r: hashlib.sha256(f"{seed}|{r['expediente']}".encode()).hexdigest()
        )
        for key, rows in strata.items()
    }
    quotas = {key: len(rows) for key, rows in ranked.items() if len(rows) <= CENSUS_MAX}
    rest = {key: rows for key, rows in ranked.items() if key not in quotas}
    budget = max(size - sum(quotas.values()), 2 * len(rest))
    population = sum(len(rows) for rows in rest.values()) or 1
    for key, rows in rest.items():
        quotas[key] = min(len(rows), max(2, round(budget * len(rows) / population)))
    selected = []
    for key in sorted(ranked):
        total, taken = len(ranked[key]), quotas[key]
        for row in ranked[key][:taken]:
            selected.append(
                {
                    **row,
                    "estrato": key,
                    "tamano_del_estrato": total,
                    "casos_en_la_muestra": taken,
                    "probabilidad_de_seleccion": round(taken / total, 6),
                    "peso": round(total / taken, 6),
                    "nivel_de_evidencia": levels.get(str(row["expediente"]), {}).get(
                        "nivel", "sin_medir"
                    ),
                }
            )
    return selected


DECIDED_VERDICTS = (
    "correcto",
    "marca_comercial",
    "grupo_empresarial",
    "dominio_compartido",
    "incorrecto",
    "marca_o_grupo",
)


def stratified_precision(strata: dict, sizes: dict, *, hits: tuple[str, ...]):
    """(estimación, intervalo normal 95 %, población cubierta) del estimador estratificado.

    Solo cuentan los veredictos cerrados; cada estrato pesa por su tamaño en la población y se
    aplica la corrección por población finita. La estimación usa la proporción observada y la
    varianza la proporción con corrección de Laplace. Estratos censados aportan varianza cero."""
    import math

    covered = {k: sizes[k] for k, c in strata.items() if sum(c[v] for v in DECIDED_VERDICTS)}
    if not covered:
        return None, None, {}
    population = sum(covered.values())
    mean = variance = 0.0
    for key, size in covered.items():
        counter = strata[key]
        n = sum(counter[v] for v in DECIDED_VERDICTS)
        x = sum(counter[v] for v in hits)
        p = x / n
        # Para la varianza se usa la proporción con corrección de Laplace: un estrato con todos
        # los casos correctos (o incorrectos) no debe aportar varianza cero con pocos casos.
        p_var = (x + 1) / (n + 2)
        weight = size / population
        fpc = 1 - n / size if size else 0
        mean += weight * p
        variance += weight**2 * fpc * p_var * (1 - p_var) / max(n - 1, 1)
    half = 1.96 * math.sqrt(variance)
    return (
        round(mean, 4),
        [round(max(0.0, mean - half), 4), round(min(1.0, mean + half), 4)],
        covered,
    )


def score_identity_annotations(sample: list[dict], annotations: list[dict]) -> dict:
    """Precisión solo con anotaciones válidas: revisor humano identificado y veredicto cerrado.

    `correcto` cuenta como acierto; `incorrecto` y `marca_o_grupo` como error. `no_determinable`
    y los casos sin anotar no se imputan: se informan aparte. La estimación global pondera cada
    estrato por su tamaño (estimador estratificado) con un intervalo normal al 95 %."""

    valid = {
        "correcto",
        "marca_comercial",
        "grupo_empresarial",
        "dominio_compartido",
        "incorrecto",
        "marca_o_grupo",
        "no_determinable",
    }
    by_id = {str(a.get("expediente")): a for a in annotations}
    strata: dict[str, Counter] = {}
    sizes: dict[str, int] = {}
    unresolved = []
    for row in sample:
        sizes[row["estrato"]] = int(row.get("tamano_del_estrato") or 0)
        annotation = by_id.get(str(row["expediente"]))
        verdict = (annotation or {}).get("veredicto", "").strip().lower()
        reviewer = (annotation or {}).get("revisor", "").strip()
        if verdict not in valid or not reviewer or reviewer.lower() in {"automatico", "claude"}:
            unresolved.append(row["expediente"])
            continue
        strata.setdefault(row["estrato"], Counter())[verdict] += 1
    resolved = Counter()
    for counter in strata.values():
        resolved.update(counter)
    strict = stratified_precision(strata, sizes, hits=("correcto",))
    broad = stratified_precision(strata, sizes, hits=("correcto", "marca_comercial"))
    decided = sum(resolved[v] for v in valid if v != "no_determinable")
    estimate, interval, covered = strict
    return {
        "muestra": len(sample),
        "anotadas_validas": sum(resolved.values()),
        "sin_resolver": len(unresolved),
        "veredictos": dict(resolved),
        "precision_simple_de_la_muestra": round(resolved["correcto"] / decided, 4)
        if decided
        else None,
        "precision_amplia_estratificada": broad[0],
        "intervalo_95_amplia": broad[1],
        "precision_estratificada": estimate,
        "intervalo_95": interval,
        "poblacion_cubierta_por_estratos": sum(covered.values()),
        "por_estrato": {
            key: dict(counter) | {"n": sum(counter.values())} for key, counter in strata.items()
        },
        "nota": (
            "Solo con revisor humano y veredicto cerrado. No se imputan casos sin anotar ni "
            "no_determinable. Sin referencias independientes la precision queda sin determinar."
        ),
    }


def page_identity_signals(
    ruc: str, razon_social: str, pages: list[dict], trade_name: str = "", domain: str = ""
) -> dict:
    """Señales de identidad en las páginas capturadas: RUC propio, razón social y otros RUC."""
    from html import unescape

    from etl.common import partes_nombre

    base, _ = partes_nombre(razon_social)
    own_ruc_urls, name_urls, others = [], [], set()
    names = [normalizar(t) for t in (*tokens_distintivos(razon_social), trade_name) if t]
    names = [n for n in names if len(n) >= 4]
    host = normalizar(domain.replace(".", " ").replace("-", " "))
    named_by_surface = False
    for page in pages:
        path = page.get("path")
        if page.get("status") != 200 or not path or not Path(path).is_file():
            continue
        raw = Path(path).read_bytes().decode("utf-8", errors="replace")
        text = unescape(re.sub(r"<[^>]*>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)))
        if page is pages[0] or not named_by_surface:
            surface = normalizar(identity_surface(raw.encode())) + " " + host
            named_by_surface = named_by_surface or any(n in surface for n in names)
        if ruc and re.search(rf"\b{re.escape(ruc)}\b", text):
            own_ruc_urls.append(page["url"])
        if len(base.split()) >= 2 and f" {base} " in f" {normalizar(text)} ":
            name_urls.append(page["url"])
        others |= set(re.findall(r"\bR\.?U\.?C\.?\s*[:#.-]?\s*([0-9]{13})\b", text, re.I)) - {ruc}
    return {
        "ruc_en_paginas": own_ruc_urls,
        "razon_social_en_paginas": name_urls,
        "otros_ruc_en_paginas": sorted(others),
        "se_nombra_a_si_misma": named_by_surface,
    }


def identity_corroboration(discovery_rows: list[dict], captures: list[dict]) -> dict:
    """Corroboración de identidad en las páginas capturadas de todas las verificadas.

    Cuenta cuántas muestran el RUC propio, la razón social completa, un RUC distinto o se nombran
    a sí mismas. Es una señal adicional al mecanismo de aceptación y no equivale a precisión."""
    levels = identity_levels(discovery_rows, captures)
    totals: dict[str, Counter] = {}
    shared = Counter(
        r.get("dominio_descubierto") for r in discovery_rows if r.get("dominio_descubierto")
    )
    classes: Counter = Counter()
    for row in discovery_rows:
        signals = levels.get(str(row["expediente"]))
        if signals is None:
            continue
        bucket = totals.setdefault(identity_mechanism(row).split(":")[0], Counter())
        bucket["verificadas"] += 1
        bucket["ruc_propio_en_paginas"] += bool(signals["ruc_en_paginas"])
        bucket["razon_social_en_paginas"] += bool(signals["razon_social_en_paginas"])
        bucket["ruc_distinto_en_paginas"] += bool(signals["otros_ruc_en_paginas"])
        bucket["se_nombra_a_si_misma"] += signals["se_nombra_a_si_misma"]
        bucket[signals["nivel"]] += 1
        trade = normalizar(row.get("nombre_comercial_sri") or "")
        mechanism = identity_mechanism(row).split(":")[0].removesuffix("_interior")
        classes[
            automatic_identity_class(
                signals,
                mechanism,
                shared[row.get("dominio_descubierto")],
                bool(trade and trade not in normalizar(row["nombre"])),
            )[0]
        ] += 1
    overall = Counter()
    for bucket in totals.values():
        overall.update(bucket)
    return {
        "total": dict(overall),
        "por_mecanismo": {key: dict(value) for key, value in sorted(totals.items())},
        "clasificacion_automatica": dict(classes.most_common()),
        "nota": "Corroboracion en paginas capturadas; no es precision independiente.",
    }


def _capture_error_kind(page: dict, reason: str) -> str:
    if reason.startswith("rastreo_interior"):
        return "rastreo_interior"
    if reason == "respuesta_no_html":
        return (
            "respuesta_no_html" if page.get("status") in (200, None) else f"http_{page['status']}"
        )
    if page.get("status"):
        return f"http_{page['status']}"
    return "red" if "urlopen" in reason or reason.startswith("<") else "otro"


def capture_errors(captures: list[dict]) -> dict:
    """Cuantifica las páginas que no se pudieron capturar, por dominio y por tipo de error.

    Un DAG puede terminar en éxito con errores individuales: este registro los hace visibles."""
    rows, kinds = [], Counter()
    domains_with_error, total, ok = set(), 0, 0
    for capture in captures:
        for page in capture.get("paginas", []):
            total += 1
            if page.get("status") == 200 and not page.get("error"):
                ok += 1
                continue
            reason = str(page.get("error") or f"http_{page.get('status')}")
            kinds[_capture_error_kind(page, reason)] += 1
            domains_with_error.add(capture["dominio"])
            rows.append(
                {
                    "expediente": capture["expediente"],
                    "ruc_referencia": capture.get("ruc_referencia"),
                    "dominio": capture["dominio"],
                    "url": page.get("url"),
                    "categoria": page.get("categoria"),
                    "error": reason[:200],
                }
            )
    return {
        "dominios": len(captures),
        "paginas": total,
        "paginas_200": ok,
        "paginas_con_error": len(rows),
        "dominios_con_error": len(domains_with_error),
        "dominios_sin_ninguna_pagina_200": sum(
            1 for c in captures if not any(p.get("status") == 200 for p in c.get("paginas", []))
        ),
        "errores_por_tipo": dict(kinds.most_common()),
        "filas": sorted(rows, key=lambda r: (r["expediente"], r["url"] or "")),
    }


_VOLATILE = {"fecha_captura", "capturado_en", "actualizado_en", "reused", "path", "content_sha256"}


def _stable(value):
    """Quita lo que cambia por corrida (fechas, rutas, banderas de reutilización)."""
    if isinstance(value, dict):
        return {k: _stable(v) for k, v in sorted(value.items()) if k not in _VOLATILE}
    if isinstance(value, list):
        return [_stable(v) for v in value]
    return value


def _digest(value) -> str:
    return sha256_bytes(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode())


def run_snapshot(discovery_rows: list[dict], captures: list[dict], profiles: list[dict]) -> dict:
    """Vista normalizada de una corrida por RUC para compararla con otra."""
    discovery = {}
    for row in discovery_rows:
        portada = json.loads(row.get("portada") or "null") or {}
        discovery[row["ruc_referencia"]] = {
            "estado": row.get("estado_descubrimiento"),
            "dominio": row.get("dominio_descubierto"),
            "evidencia": row.get("evidencia"),
            "portada_sha256": portada.get("sha256"),
        }
    pages = {
        c["ruc_referencia"]: sorted(
            (p.get("url"), p.get("status"), p.get("sha256"), p.get("error")) for p in c["paginas"]
        )
        for c in captures
    }
    domains = {c["ruc_referencia"]: c["dominio"] for c in captures}
    domains |= {r: v["dominio"] for r, v in discovery.items() if v.get("dominio")}
    return {
        "descubrimiento": discovery,
        "capturas": pages,
        "perfiles": {p["ruc_referencia"]: _stable(p) for p in profiles},
        "dominios": domains,
    }


def compare_runs(
    a: dict, b: dict, responses_a: dict | None = None, responses_b: dict | None = None
):
    """Diferencias entre dos corridas y su origen.

    `responses_*` mapea URL a (estado, sha256) de las respuestas grabadas. Una diferencia es
    `externa` si alguna respuesta del dominio cambió entre corridas; `interna` si todas las
    respuestas son idénticas y aun así el resultado difiere; `sin_grabacion` si no hay con qué
    decidirlo."""
    differences = []
    for level in ("descubrimiento", "capturas", "perfiles"):
        for ruc in sorted(set(a[level]) | set(b[level])):
            left, right = a[level].get(ruc), b[level].get(ruc)
            if left == right:
                continue
            fields = (
                sorted(
                    k
                    for k in set(left or {}) | set(right or {})
                    if (left or {}).get(k) != (right or {}).get(k)
                )
                if isinstance(left, dict) and isinstance(right, dict)
                else ["presente_solo_en_" + ("a" if right is None else "b")]
                if left is None or right is None
                else ["paginas"]
            )
            domain = a["dominios"].get(ruc) or b["dominios"].get(ruc)
            if responses_a is None or responses_b is None or not domain:
                origin = "sin_grabacion"
            else:
                urls = {u for u in (*responses_a, *responses_b) if f"//{domain}/" in u + "/"}
                changed = any(responses_a.get(u) != responses_b.get(u) for u in urls)
                origin = "externa" if changed else "interna"
            differences.append(
                {"ruc": ruc, "nivel": level, "campos": fields, "dominio": domain, "origen": origin}
            )
    hashes = {
        level: [_digest(a[level]), _digest(b[level])]
        for level in ("descubrimiento", "capturas", "perfiles")
    }
    return {
        "identicas": not differences,
        "empresas": {"a": len(a["descubrimiento"]), "b": len(b["descubrimiento"])},
        "huellas_normalizadas": hashes,
        "diferencias": len(differences),
        "por_origen": dict(Counter(d["origen"] for d in differences)),
        "por_nivel": dict(Counter(d["nivel"] for d in differences)),
        "detalle": differences[:200],
    }


def discovery_diff(before: list[dict], after: list[dict]) -> dict:
    """Cambios entre dos descubrimientos por expediente, RUC y dominio.

    Separa cambios de estado, de dominio y solo de mecanismo de identidad (la etiqueta antes de
    `|`). Una fila presente solo en un lado se informa aparte."""
    a = {r["expediente"]: r for r in before}
    b = {r["expediente"]: r for r in after}

    def mechanism(row: dict) -> str:
        return (row.get("evidencia") or "").split("|", 1)[0].split(":", 1)[0]

    changes, transitions, labels = [], Counter(), Counter()
    for key in sorted(set(a) & set(b), key=lambda k: int(k)):
        old, new = a[key], b[key]
        kinds = []
        if old["ruc_referencia"] != new["ruc_referencia"]:
            kinds.append("ruc")
        if old["estado_descubrimiento"] != new["estado_descubrimiento"]:
            kinds.append("estado")
            transitions[f"{old['estado_descubrimiento']}->{new['estado_descubrimiento']}"] += 1
        if (old.get("dominio_descubierto") or "") != (new.get("dominio_descubierto") or ""):
            kinds.append("dominio")
        if new["estado_descubrimiento"] == old[
            "estado_descubrimiento"
        ] == "verificado" and mechanism(old) != mechanism(new):
            kinds.append("mecanismo")
            labels[f"{mechanism(old)}->{mechanism(new)}"] += 1
        if kinds:
            changes.append(
                {
                    "expediente": key,
                    "ruc": new["ruc_referencia"],
                    "cambios": kinds,
                    "estado": [old["estado_descubrimiento"], new["estado_descubrimiento"]],
                    "dominio": [old.get("dominio_descubierto"), new.get("dominio_descubierto")],
                    "evidencia": [old.get("evidencia"), new.get("evidencia")],
                }
            )
    verified = {k for k, r in a.items() if r["estado_descubrimiento"] == "verificado"}
    verified_after = {k for k, r in b.items() if r["estado_descubrimiento"] == "verificado"}
    return {
        "filas": {"a": len(a), "b": len(b)},
        "solo_en_a": sorted(set(a) - set(b), key=int),
        "solo_en_b": sorted(set(b) - set(a), key=int),
        "verificadas": {
            "a": len(verified),
            "b": len(verified_after),
            "ganadas": len(verified_after - verified),
            "perdidas": len(verified - verified_after),
        },
        "transiciones_de_estado": dict(transitions.most_common()),
        "cambios_de_mecanismo": dict(labels.most_common()),
        "cambios": len(changes),
        "por_tipo": dict(Counter(kind for c in changes for kind in c["cambios"])),
        "detalle": changes,
    }


def declared_by(source: str) -> str:
    """Quién declaró el dominio para el RUC, según la URL de la fuente de descubrimiento."""
    if "compraspublicas.gob.ec" in source:
        return "SERCOP: la empresa lo declaró con su RUC en contratación pública"
    if "proecuadorb2b.com.ec" in source:
        return "ProEcuador: directorio de exportadores, por RUC"
    if "redirigido_desde" in source:
        return "Redirección desde un dominio declarado"
    return "Semilla documentada (Turismo, SRI u otra fuente por RUC)" if source else "Sin fuente"


def automatic_identity_class(
    signals: dict, mechanism: str, shared_domain: int, brand_differs: bool
) -> tuple[str, str]:
    """Clasificación automática previa a la revisión humana. No es un veredicto.

    Categorías: identidad_juridica_confirmada, marca_comercial, dominio_compartido,
    identidad_contradictoria y evidencia_insuficiente. "Grupo empresarial" solo puede
    decidirlo un revisor, porque exige conocer la relación societaria."""
    own = bool(signals.get("ruc_en_paginas"))
    if signals.get("otros_ruc_en_paginas") and not own:
        return "identidad_contradictoria", "la página muestra otro RUC y no el propio"
    if own or signals.get("razon_social_en_paginas"):
        return "identidad_juridica_confirmada", "RUC o razón social completa visible en la página"
    if mechanism in {"ruc", "razon_social"}:
        # La página de contacto o legal que mostró el RUC o la razón social durante el
        # descubrimiento no siempre se conserva entre las páginas capturadas.
        return "identidad_juridica_confirmada", "RUC o razón social hallados al verificar"
    if shared_domain > 1:
        return "dominio_compartido", f"{shared_domain} empresas de la cohorte declaran el dominio"
    if mechanism in {"nombre_comercial_sri", "nombre_comercial", "marca_documentada"}:
        if brand_differs:
            return "marca_comercial", "nombre comercial registrado distinto de la razón social"
        return "marca_comercial", "nombre comercial registrado visible"
    return "evidencia_insuficiente", "solo coinciden palabras del nombre; requiere revisión"


def contradicting_cohort_ruc(signals: dict, cohort_rucs: set[str]) -> str | None:
    """RUC de otra empresa de la cohorte visible en las páginas capturadas cuando el propio no
    aparece en ninguna. Los RUC ajenos a la cohorte (proveedores, pasarelas) no cuentan."""
    if signals.get("ruc_en_paginas"):
        return None
    rivals = sorted(set(signals.get("otros_ruc_en_paginas") or ()) & cohort_rucs)
    return rivals[0] if rivals else None


_PROMOTION = re.compile(
    r"%\s*(de\s+)?descuento|compra ahora|env[ií]o gratis|black friday|ofertas? del mes", re.I
)
_MARKUP = re.compile(r"function\s*\(|\bvar\s+\w+\s*=|</?\w+[^>]*>|\{\s*\"", re.I)


def semantic_audit(profiles: list[dict]) -> dict:
    """Señales de texto no corporativo en los perfiles publicados, por campo.

    Cuenta publicidad, restos de código o HTML, misión igual a visión y textos idénticos en
    empresas distintas (plantillas). Son señales para revisar, no errores confirmados."""
    flags: dict[str, Counter] = {}
    texts: dict[tuple[str, str], set] = {}
    for profile in profiles:
        for name in _LONG_TEXT_FIELDS:
            value = profile.get(name)
            if not value:
                continue
            bucket = flags.setdefault(name, Counter())
            bucket["con_valor"] += 1
            if _PROMOTION.search(value):
                bucket["publicidad"] += 1
            if _MARKUP.search(value):
                bucket["codigo_o_html"] += 1
            if rejected_text(name, value):
                bucket["rechazable_" + rejected_text(name, value)] += 1
            key = (name, normalizar(value)[:200])
            texts.setdefault(key, set()).add(profile.get("expediente"))
        if profile.get("mision") and profile.get("mision") == profile.get("vision"):
            flags.setdefault("mision", Counter())["igual_a_vision"] += 1
    for (name, _), companies in texts.items():
        if len(companies) > 1:
            flags[name]["texto_repetido_en_otra_empresa"] += len(companies)
    return {
        "por_campo": {name: dict(counter) for name, counter in sorted(flags.items())},
        "perfiles": len(profiles),
        "nota": "Señales automáticas para revisión; no se corrigen ni se eliminan por sí solas.",
    }


def review_sheet_html(rows: list[dict], *, seed: str, population: int) -> str:
    """Hoja de revisión humana en HTML: un caso por fila con enlaces a sitio, fuente y páginas.

    Solo muestra datos; los veredictos se registran en el CSV de la misma muestra."""
    from html import escape

    def link(url: str, text: str) -> str:
        if not url or not url.startswith(("http://", "https://")):
            return escape(text or "")
        return f'<a href="{escape(url)}" target="_blank" rel="noreferrer">{escape(text)}</a>'

    body = []
    for n, row in enumerate(rows, 1):
        pages = [u.strip() for u in (row.get("paginas_para_revisar") or "").split(";") if u.strip()]
        body.append(
            "<tr>"
            f"<td>{n}</td>"
            f"<td><b>{escape(row['razon_social'])}</b><br>RUC {escape(row['ruc_referencia'])}"
            f"<br><small>Nombre comercial SRI: {escape(row.get('nombre_comercial_sri') or '—')}"
            f"</small></td>"
            f"<td>{link(row['enlace_del_sitio'], row['dominio'])}<br><small>"
            + " · ".join(link(u, f"p{i}") for i, u in enumerate(pages[:6], 1))
            + "</small></td>"
            f"<td>{escape(row['como_se_acepto'])}<br><small>{escape(row['fuente_del_dominio'])}"
            f" ({link(row.get('enlace_de_la_fuente', ''), 'fuente')})</small></td>"
            f"<td>RUC visible: {escape(row['ruc_visible_en_paginas'])}<br>"
            f"Razón social visible: {escape(row['razon_social_visible_en_paginas'])}<br>"
            f"Otros RUC: {escape(row['otros_ruc_en_paginas'] or '—')}</td>"
            f"<td><b>{escape(row['clasificacion_automatica'])}</b><br>"
            f"<small>{escape(row['motivo_clasificacion'])}</small></td>"
            f"<td><small>{escape(row['estrato'])}<br>peso {escape(str(row['peso']))}</small></td>"
            "</tr>"
        )
    return (
        "<!doctype html><html lang='es'><meta charset='utf-8'>"
        "<title>Revisión de identidad</title><style>body{font:14px system-ui;margin:20px}"
        "table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:6px;"
        "vertical-align:top}th{background:#eef}small{color:#555}</style>"
        f"<h1>Revisión humana de identidad empresa-dominio</h1><p>{len(rows)} casos de una "
        f"población de {population} verificadas. Semilla <code>{escape(seed)}</code>. La "
        "clasificación automática no es un veredicto. Registre <code>revisor</code>, "
        "<code>veredicto</code> (correcto, marca_comercial, grupo_empresarial, "
        "dominio_compartido, incorrecto, no_determinable) y <code>observacion</code> en el CSV "
        "de la misma muestra. Fuentes independientes para contrastar el RUC: "
        "<a href='https://srienlinea.sri.gob.ec/sri-en-linea/SriRucWeb/ConsultaRuc/Consultas/"
        "consultaRuc'>consulta de RUC del SRI</a> y <a href='https://appscvsgeneral.supercias."
        "gob.ec/consultaCompanias/societario/busquedaCompanias.jsf'>consulta de compañías de "
        "la SCVS</a>.</p><table><tr><th>#</th><th>Empresa</th><th>Sitio y páginas</th>"
        "<th>Cómo se aceptó</th><th>Señales en las páginas</th><th>Clasificación automática"
        "</th><th>Estrato</th></tr>" + "".join(body) + "</table></html>"
    )
