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

from etl.common import normalizar, sha256_bytes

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
            if attr in _LONG_TEXT_FIELDS and _boilerplate(clean):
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
    ):
        if evidence.startswith(key):
            return f"{label}:{interior}"
    return "otro:" + evidence[:30]


def identity_sample(
    discovery_rows: list[dict], *, size: int, seed: str, strata_key=None
) -> list[dict]:
    """Muestra reproducible de verificadas, estratificada por categoría y mecanismo.

    Cada estrato recibe al menos un caso y el resto se reparte en proporción a su tamaño. Dentro
    del estrato se ordena por SHA-256(semilla|expediente), así que no depende del orden de
    entrada ni de generadores aleatorios."""
    import hashlib

    verified = [r for r in discovery_rows if r.get("estado_descubrimiento") == "verificado"]
    strata: dict[tuple[str, str], list[dict]] = {}
    for row in verified:
        key = (row.get("categoria_referencia") or "sin_categoria", identity_mechanism(row))
        strata.setdefault(key, []).append(row)
    if not strata or size <= 0:
        return []
    ranked = {
        key: sorted(
            rows,
            key=lambda r: hashlib.sha256(f"{seed}|{r['expediente']}".encode()).hexdigest(),
        )
        for key, rows in strata.items()
    }
    total = len(verified)
    quotas = {
        key: min(len(rows), max(1, round(size * len(rows) / total))) for key, rows in ranked.items()
    }
    selected = []
    for key in sorted(ranked):
        for row in ranked[key][: quotas[key]]:
            selected.append({**row, "estrato": "|".join(key)})
    return selected[: max(size, len(strata))]


def score_identity_annotations(sample: list[dict], annotations: list[dict]) -> dict:
    """Precisión solo con anotaciones válidas: revisor humano identificado y veredicto cerrado.

    Los demás casos se informan como sin resolver. Nunca se imputa un veredicto."""
    valid = {"correcto", "incorrecto", "marca_o_grupo", "no_determinable"}
    by_id = {str(a.get("expediente")): a for a in annotations}
    strata: dict[str, Counter] = {}
    unresolved = []
    for row in sample:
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
    decided = resolved["correcto"] + resolved["incorrecto"] + resolved["marca_o_grupo"]
    return {
        "muestra": len(sample),
        "anotadas_validas": sum(resolved.values()),
        "sin_resolver": len(unresolved),
        "veredictos": dict(resolved),
        "precision_identidad": round(resolved["correcto"] / decided, 4) if decided else None,
        "por_estrato": {
            key: dict(counter) | {"n": sum(counter.values())} for key, counter in strata.items()
        },
        "nota": "Precision solo sobre anotaciones con revisor humano y veredicto cerrado.",
    }


def page_identity_signals(ruc: str, razon_social: str, pages: list[dict]) -> dict:
    """Señales de identidad en las páginas capturadas: RUC propio, razón social y otros RUC."""
    from html import unescape

    from etl.common import partes_nombre

    base, _ = partes_nombre(razon_social)
    own_ruc_urls, name_urls, others = [], [], set()
    for page in pages:
        path = page.get("path")
        if page.get("status") != 200 or not path or not Path(path).is_file():
            continue
        raw = Path(path).read_bytes().decode("utf-8", errors="replace")
        text = unescape(re.sub(r"<[^>]*>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)))
        if ruc and re.search(rf"\b{re.escape(ruc)}\b", text):
            own_ruc_urls.append(page["url"])
        if len(base.split()) >= 2 and f" {base} " in f" {normalizar(text)} ":
            name_urls.append(page["url"])
        others |= set(re.findall(r"\bR\.?U\.?C\.?\s*[:#.-]?\s*([0-9]{13})\b", text, re.I)) - {ruc}
    return {
        "ruc_en_paginas": own_ruc_urls,
        "razon_social_en_paginas": name_urls,
        "otros_ruc_en_paginas": sorted(others),
    }


def identity_corroboration(discovery_rows: list[dict], captures: list[dict]) -> dict:
    """Corroboración de identidad en las páginas capturadas de todas las verificadas.

    Cuenta cuántas muestran el RUC propio, la razón social completa o un RUC distinto. Es una señal
    adicional al mecanismo de aceptación y no equivale a precisión."""
    by_company = {str(c["expediente"]): c for c in captures}
    totals: dict[str, Counter] = {}
    for row in discovery_rows:
        if row.get("estado_descubrimiento") != "verificado":
            continue
        capture = by_company.get(str(row["expediente"]))
        if not capture:
            continue
        signals = page_identity_signals(row["ruc_referencia"], row["nombre"], capture["paginas"])
        bucket = totals.setdefault(identity_mechanism(row).split(":")[0], Counter())
        bucket["verificadas"] += 1
        bucket["ruc_propio_en_paginas"] += bool(signals["ruc_en_paginas"])
        bucket["razon_social_en_paginas"] += bool(signals["razon_social_en_paginas"])
        bucket["ruc_distinto_en_paginas"] += bool(signals["otros_ruc_en_paginas"])
    overall = Counter()
    for bucket in totals.values():
        overall.update(bucket)
    return {
        "total": dict(overall),
        "por_mecanismo": {key: dict(value) for key, value in sorted(totals.items())},
        "nota": "Corroboracion en paginas capturadas; no es precision independiente.",
    }
