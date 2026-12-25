"""Descubrimiento por RUC con fuentes documentadas y captura limitada al mismo host."""

from __future__ import annotations

import re
import socket
import ssl
import time
import urllib.error
import urllib.request
import urllib.robotparser
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse
from xml.etree import ElementTree

from sqlalchemy import text

from etl.common import normalizar, partes_nombre, sha256_bytes, tokens_distintivos
from etl.procesamiento.company_profiles import identity_surface

PILOT_PER_CATEGORY = 10
MIN_INTERVAL_SECONDS = 3.0
MAX_CRAWL_DELAY = 10.0
SLOW_CRAWL_LIMIT = 60.0
SLOW_SITE_PAGES = 3
MAX_CANDIDATES = 3
MAX_CONCURRENT_DOMAINS = 3
MAX_PAGES_PER_DOMAIN = 12
LINKS_PER_CATEGORY = 2
MAX_CRAWL_DEPTH = 2
CRAWL_STRATEGY = "enlaces-v1"
TIMEOUT_SECONDS = 15
USER_AGENT = "ObservatorioEPN-Bot/0.1 (+https://github.com/; fines academicos, Componente B)"
_RELEVANT_PATH_HINTS = (
    "nosotros",
    "quienes-somos",
    "quienes_somos",
    "about",
    "empresa",
    "compania",
    "productos",
    "servicios",
    "contacto",
    "mision",
    "vision",
)

# Categorías de página interior que alimentan el perfil, en orden de prioridad.
_INTERIOR_CATEGORIES = {
    "nosotros": r"nosotros|qui[eé]nes[- _]?somos|acerca[- _]de|about|la[- _]empresa|"
    r"nuestra[- _]empresa|compa[nñ][ií]a|corporativo",
    "historia": r"historia|trayectoria|our[- _]story",
    "mision_vision": r"misi[oó]n|visi[oó]n|valores|filosof[ií]a|principios|prop[oó]sito",
    "productos": r"productos|products|soluciones|l[ií]neas",
    "servicios": r"servicios|services",
    "contacto": r"contacto|cont[aá]ctanos|contact|ubicaci[oó]n|d[oó]nde[- _]estamos|"
    r"sucursales|oficinas",
}
# Páginas donde una empresa suele declarar su razón social o RUC.
_IDENTITY_LINKS = (
    ("legal", r"t[eé]rminos|condiciones|privacidad|aviso[- _]legal|datos[- _]personales"),
    ("contacto", _INTERIOR_CATEGORIES["contacto"]),
    ("nosotros", _INTERIOR_CATEGORIES["nosotros"]),
)
_LINK_EXCLUDED = re.compile(
    r"tienda|shop|store|carrito|cart|checkout|pedido|login|ingres|registr|cuenta|account|"
    r"blog|noticia|news|prensa|evento|promoci|oferta|cup[oó]n|trabaja|empleo|bolsa[- _]de|"
    r"careers|wp-json|feed|/tag/|categor|buscar|search|/page/\d|descarga|download",
    re.I,
)
_LINK_FILE = re.compile(
    r"\.(?:pdf|jpe?g|png|gif|svg|webp|zip|rar|docx?|xlsx?|pptx?|mp[34]|xml|json|css|js)$", re.I
)
_SHALLOW_CATEGORIES = {"productos", "servicios"}


def classify_link(url: str, label: str) -> str | None:
    """Categoría de una página interior por el texto del enlace y, si no, por su ruta."""
    path = urlparse(url).path.lower()
    text = normalizar(label).lower() if label else ""
    for category, pattern in _INTERIOR_CATEGORIES.items():
        if text and re.search(pattern, text, re.I) and len(text.split()) <= 6:
            return category
    for category, pattern in _INTERIOR_CATEGORIES.items():
        if re.search(pattern, path, re.I):
            return category
    return None


def select_interior_links(
    links: Iterable[tuple[str, str]],
    domain: str,
    *,
    categories: Iterable[str],
    exclude: set[str],
    limit: int,
    classifier=classify_link,
    per_category: int = 1,
) -> list[tuple[str, str]]:
    """Hasta `per_category` enlaces reales por categoría, los más cortos primero. Mismo sitio,
    HTTPS, sin consultas, sin tiendas ni noticias."""
    wanted = list(categories)
    best: dict[str, dict[str, tuple[int, int]]] = {}
    for url, label in links:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if (
            parsed.scheme != "https"
            or host.removeprefix("www.") != domain.removeprefix("www.")
            or parsed.query
            or parsed.port not in (None, 443)
            or url in exclude
            or _LINK_FILE.search(parsed.path)
            or _LINK_EXCLUDED.search(parsed.path.lower() + " " + (label or "").lower())
        ):
            continue
        segments = [part for part in parsed.path.split("/") if part]
        if not segments or len(segments) > 3:
            continue
        category = classifier(url, label)
        if category not in wanted or (category in _SHALLOW_CATEGORIES and len(segments) > 2):
            continue
        rank = (len(segments), len(parsed.path))
        found = best.setdefault(category, {})
        if url not in found or rank < found[url]:
            found[url] = rank
    chosen: list[tuple[str, str]] = []
    for category in (c for c in wanted if c in best):
        ranked = sorted(best[category].items(), key=lambda item: item[1])[:per_category]
        chosen += [(ascii_url(url), category) for url, _ in ranked]
    return chosen[:limit]


def identity_links(
    links: Iterable[tuple[str, str]], domain: str, *, exclude: set[str], limit: int
) -> list[tuple[str, str]]:
    """Enlaces del mismo sitio donde suele figurar la razón social o el RUC (contacto, legal)."""
    chosen: list[tuple[str, str]] = []
    for category, pattern in _IDENTITY_LINKS:

        def only(url, label, _p=pattern, _c=category):
            blob = normalizar(label or "").lower() + " " + urlparse(url).path.lower()
            return _c if re.search(_p, blob, re.I) else None

        for url, _ in select_interior_links(
            links,
            domain,
            categories=[category],
            exclude=exclude | {u for u, _ in chosen},
            limit=1,
            classifier=only,
        ):
            chosen.append((url, category))
    return chosen[:limit]


@dataclass(frozen=True)
class VerifiedDomain:
    expediente: int
    ruc_referencia: str
    nombre: str
    dominio: str
    portada: dict | None = None


def select_pilot_universe(
    connection, *, anio: int = 2025, per_category: int = PILOT_PER_CATEGORY
) -> list[dict]:
    """Top `per_category` empresas por ventas en cada categoria_referencia, para `anio`."""
    rows = (
        connection.execute(
            text("""
                SELECT categoria_referencia, expediente, nombre, ruc_referencia, ventas
                FROM (
                    SELECT categoria_referencia, expediente, nombre, ruc_referencia, ventas,
                           row_number() OVER (
                               PARTITION BY categoria_referencia
                               ORDER BY ventas DESC NULLS LAST, expediente
                           ) AS puesto
                    FROM public.v_gold_empresa e
                    JOIN public.v_gold_release r USING (release_key, release_id)
                    WHERE r.active AND anio = :anio
                ) ranked
                WHERE puesto <= :n
                ORDER BY categoria_referencia, puesto
            """),
            {"anio": anio, "n": per_category},
        )
        .mappings()
        .all()
    )
    return [dict(r) for r in rows]


def official_registry_attributes(connection, rucs: list[str]) -> dict[str, dict]:
    """Devuelve nombres/actividad publicados por SRI para dar evidencia al discovery web."""
    if not rucs:
        return {}
    rows = (
        connection.execute(
            text("""SELECT ruc,
                mode() within group (order by nullif(datos->>'nombre_comercial', ''))
                    filter (where nullif(datos->>'nombre_comercial', '') is not null)
                    as nombre_comercial,
                mode() within group (order by nullif(datos->>'actividad_economica', ''))
                    filter (where nullif(datos->>'actividad_economica', '') is not null)
                    as actividad_economica,
                mode() within group (order by nullif(datos->>'estado_contribuyente', ''))
                    filter (where nullif(datos->>'estado_contribuyente', '') is not null)
                    as estado_contribuyente,
                count(*) as establecimientos
            FROM public.registro_empresa_fuente
            WHERE fuente='sri' AND ruc = ANY(:rucs)
            GROUP BY ruc"""),
            {"rucs": rucs},
        )
        .mappings()
        .all()
    )
    return {row["ruc"]: dict(row) for row in rows}


class DomainThrottle:
    """One fetch in flight per domain, at least `min_interval` apart (or the site's own,
    capped at `max_interval` so a misdeclared robots.txt cannot stall the whole run)."""

    def __init__(
        self, min_interval: float = MIN_INTERVAL_SECONDS, max_interval: float = SLOW_CRAWL_LIMIT
    ) -> None:
        self._min_interval = min_interval
        self._max_interval = max_interval
        self._last_fetch: dict[str, float] = {}

    def wait(self, domain: str, crawl_delay: float | None) -> None:
        interval = min(max(self._min_interval, crawl_delay or 0.0), self._max_interval)
        last = self._last_fetch.get(domain)
        if last is not None:
            elapsed = time.monotonic() - last
            if elapsed < interval:
                time.sleep(interval - elapsed)
        self._last_fetch[domain] = time.monotonic()


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Follow HTTPS redirects only to the documented host or its exact `www` alias."""

    def __init__(self, host: str) -> None:
        super().__init__()
        self.host = host.lower()

    def redirect_request(self, request, response, code, message, headers, new_url):
        target = urlparse(new_url)
        target_host = (target.hostname or "").lower()
        same_site = target_host.removeprefix("www.") == self.host.removeprefix("www.")
        if target.scheme != "https" or not same_site or target.port not in (None, 443):
            return None
        return super().redirect_request(request, response, code, message, headers, new_url)


def ascii_url(url: str) -> str:
    """Codifica la ruta de una URL con acentos o espacios; el host debe ser ASCII."""
    parsed = urlparse(url)
    return parsed._replace(path=quote(parsed.path, safe="/%:@!$&'()*+,;=-._~")).geturl()


def valid_domain(domain: str) -> bool:
    return bool(re.fullmatch(r"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}", domain))


def fetch(url: str) -> tuple[int, bytes, str]:
    """Descarga una URL. Con `ETL_WEB_CACHE_MODE` graba o reproduce las respuestas."""
    from etl.fuentes import web_cache

    url = ascii_url(url)
    if web_cache.mode() == "replay":
        return web_cache.replay(url)
    try:
        result = _fetch_live(url)
    except (urllib.error.URLError, OSError, ValueError) as error:
        if web_cache.mode() == "record":
            web_cache.record(url, error=error, kind=network_error_kind(error))
        raise
    if web_cache.mode() == "record":
        web_cache.record(url, result=result)
    return result


def _fetch_live(url: str) -> tuple[int, bytes, str]:
    host = urlparse(url).hostname
    if not host:
        raise ValueError("URL sin host")
    opener = urllib.request.build_opener(SafeRedirect(host))
    for attempt in range(3):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read(4_000_001)
                if len(body) > 4_000_000:
                    raise OSError("Respuesta superior a 4 MB")
                return response.status, body, response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            retry_after = error.headers.get("Retry-After")
            try:
                delay = min(30.0, max(1.0, float(retry_after))) if retry_after else 2**attempt
            except ValueError:
                try:
                    delay = min(
                        30.0,
                        max(
                            1.0,
                            (
                                parsedate_to_datetime(retry_after) - datetime.now(UTC)
                            ).total_seconds(),
                        ),
                    )
                except (TypeError, ValueError):
                    delay = 2**attempt
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            delay = 2**attempt
        time.sleep(delay)
    raise OSError("Reintentos agotados")


VARIANT_FAILURES = {"dns_no_resuelve", "ssl_nombre_distinto", "conexion_rechazada"}


def network_error_kind(error: BaseException) -> str:
    """Causa breve de una falla de red, para distinguirla de una restricción del sitio."""
    reason = getattr(error, "reason", error)
    if isinstance(reason, ssl.SSLCertVerificationError):
        mismatch = "Hostname mismatch" in str(getattr(reason, "verify_message", ""))
        return "ssl_nombre_distinto" if mismatch else "ssl_certificado"
    if isinstance(reason, ssl.SSLError):
        return "ssl_otro"
    if isinstance(reason, socket.gaierror):
        return "dns_no_resuelve"
    if isinstance(reason, ConnectionRefusedError):
        return "conexion_rechazada"
    if isinstance(reason, TimeoutError) or "timed out" in str(reason):
        return "timeout"
    return "red"


def alternate_host(domain: str) -> str:
    """El mismo dominio con o sin `www`; no inventa ningún otro nombre."""
    return domain.removeprefix("www.") if domain.startswith("www.") else "www." + domain


def read_robots(domain: str) -> urllib.robotparser.RobotFileParser:
    """Lee robots.txt con RFC 9309: 4xx (salvo 429) = sin restricciones; 429, 5xx y fallas de red =
    se asume bloqueo total, pero `failure` distingue esa falla de un `Disallow` explícito.

    `effective_delay` recoge `Crawl-delay` o `Request-rate`. Hasta `SLOW_CRAWL_LIMIT` se respeta
    esperando; por encima, el sitio queda excluido."""
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(f"https://{domain}/robots.txt")
    parser.failure = None
    parser.effective_delay = 0.0
    try:
        status, body, _ = fetch(f"https://{domain}/robots.txt")
    except urllib.error.HTTPError as error:
        status = error.code
        body = b""
    except (urllib.error.URLError, OSError, ValueError) as error:
        parser.disallow_all = True
        parser.failure = (
            "url_invalida" if isinstance(error, ValueError) else network_error_kind(error)
        )
        return parser
    if status == 200:
        parser.parse(body.decode("utf-8", errors="replace").splitlines())
        rate = parser.request_rate(USER_AGENT)
        delay = float(parser.crawl_delay(USER_AGENT) or 0.0)
        if rate and rate.requests:
            delay = max(delay, rate.seconds / rate.requests)
        parser.effective_delay = delay
        if delay > SLOW_CRAWL_LIMIT:
            parser.disallow_all = True  # el sitio pide más espera de la que se acepta
    elif status == 429 or status >= 500:
        parser.disallow_all = True
        parser.failure = f"robots_http_{status}"
    else:
        parser.allow_all = True
    return parser


def robots_delay(parser) -> float | None:
    """Espera declarada por el sitio entre solicitudes, o None si no declara una."""
    return float(getattr(parser, "effective_delay", 0.0) or 0.0) or None


def _sitemap_locations(domain: str, parser: urllib.robotparser.RobotFileParser) -> Iterable[str]:
    sitemaps = list(parser.site_maps() or []) or [f"https://{domain}/sitemap.xml"]
    sitemap_url = sitemaps[0]
    if not sitemap_url.startswith(f"https://{domain}/") or not parser.can_fetch(
        USER_AGENT, sitemap_url
    ):
        return []
    try:
        status, body, _ = fetch(sitemap_url)
    except (urllib.error.URLError, OSError, ValueError):
        return []
    if status != 200:
        return []
    try:
        root = ElementTree.fromstring(body)  # noqa: S314
    except ElementTree.ParseError:
        return []
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    return [loc.text.strip() for loc in root.iter(f"{ns}loc") if loc.text]


def discover_pages(domain: str, parser: urllib.robotparser.RobotFileParser) -> list[str]:
    """Home page plus sitemap URLs matching 'about us'/'products' hints; never guessed paths."""
    candidates = [f"https://{domain}/"]
    for url in _sitemap_locations(domain, parser):
        if not url.startswith(f"https://{domain}/"):
            continue
        path = urlparse(url).path.lower()
        if any(hint in path for hint in _RELEVANT_PATH_HINTS):
            candidates.append(url)
        if len(candidates) >= MAX_PAGES_PER_DOMAIN:
            break
    seen = dict.fromkeys(candidates)
    return [u for u in seen if parser.can_fetch(USER_AGENT, u)]


# El Directorio de Exportadores solo se publica por HTTP. Su listado únicamente propone un
# dominio, que luego debe superar la verificación de identidad en el sitio HTTPS de la empresa.
INSECURE_SOURCE_ALLOWED = {"directorio_exportadores": "http://sgrn.proecuadorb2b.com.ec/DIREX/"}


def _documented_source(row: dict) -> bool:
    prefix = INSECURE_SOURCE_ALLOWED.get(row.get("tipo_fuente"))
    return row["fuente"].startswith("https://") or bool(prefix and row["fuente"].startswith(prefix))


def domain_sources(rows):
    """Indexa URLs corporativas documentadas sin generar nombres ni extensiones."""
    sources = {}
    for row in rows:
        # Solo usar el host de un resultado corporativo. El host de un directorio
        # pertenece al emisor del directorio y nunca identifica a la empresa.
        if row.get("tipo_fuente") == "sitio_corporativo":
            url = urlparse(row["fuente"])
        else:
            url = urlparse(row.get("web_declarada") or row.get("sitio_web", ""))
        if (
            url.scheme != "https"
            or not valid_domain(url.netloc)
            or not _documented_source(row)
            or row["captura_permitida"] != "si"
        ):
            continue
        sources.setdefault(row["ruc_referencia"], {})[url.netloc] = row["fuente"]
    return sources


def classify_domain_evidence(razon_social: str, ruc: str, page_text: str) -> tuple[str, str]:
    """(estado, evidencia): verificado/ambiguo/no_encontrado, nunca se adivina a ciegas."""
    if not page_text:
        return "no_encontrado", "sin_contenido"
    if ruc and re.search(rf"\b{re.escape(ruc)}\b", page_text):
        return "verificado", "ruc_en_pagina"
    conflicts = sorted(
        set(re.findall(r"\bR\.?U\.?C\.?\s*[:#.-]?\s*([0-9]{13})\b", page_text, re.I)) - {ruc}
    )
    if conflicts:
        return "ambiguo", "ruc_distinto_en_pagina:" + ",".join(conflicts)
    base, comercial = partes_nombre(razon_social)
    normalized_text = normalizar(page_text)
    if len(base.split()) >= 2 and f" {base} " in f" {normalized_text} ":
        return "verificado", "razon_social_en_pagina"
    if comercial and f" {comercial} " in f" {normalized_text} ":
        return "verificado", "nombre_comercial_en_pagina"
    tokens = tokens_distintivos(razon_social)
    hits = [t for t in tokens if t in normalized_text]
    if hits:
        return "ambiguo", "token_parcial_en_pagina:" + ",".join(hits[:3])
    return "no_encontrado", "sin_coincidencia"


_REDIRECT_CODES = (301, 302, 303, 307, 308)
_NON_COMPANY_REDIRECT_HOSTS = (
    "facebook.com",
    "instagram.com",
    "linkedin.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "google.com",
    "wa.me",
)
IDENTITY_PAGES = 3


def _distinctive_name_evidence(
    razon_social: str, page_text: str, surface: str, domain: str
) -> str | None:
    """Evidencia intermedia: el nombre distintivo completo aparece en la página.

    Se exigen todos los tokens distintivos y que la página se nombre a sí misma con alguno (título,
    `og:site_name`, primer encabezado o dominio). Un único token debe tener al menos cinco letras.
    Es un mecanismo aparte, con su nombre, para poder medir su precisión por separado."""
    tokens = tokens_distintivos(razon_social)
    text = f" {normalizar(page_text)} "
    if not tokens or not all(token in text for token in tokens):
        return None
    host = normalizar(domain.replace(".", " ").replace("-", " "))
    named = normalizar(surface) + " " + host
    if not any(token in named for token in tokens):
        return None  # solo se menciona dentro del texto: no basta
    if len(tokens) >= 2:
        return "todos_los_tokens_en_pagina"
    return "nombre_distintivo_en_titulo" if len(tokens[0]) >= 5 else None


def _page_text(body: bytes) -> str:
    html = body.decode("utf-8", errors="replace")
    visible = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html)
    return unescape(re.sub(r"<[^>]*>", " ", visible))


INTERMEDIATE_EVIDENCE = ("nombre_distintivo_en_titulo", "todos_los_tokens_en_pagina")


def preferred_identity_evidence(evidence: str, body: bytes, official_trade_name: str) -> str | None:
    """Evidencia más fuerte para una verificada con evidencia intermedia, o None.

    Reproduce sin red la precedencia de `discover_and_validate_domain`: si la misma portada muestra
    el nombre comercial del SRI, esa es la evidencia que corresponde. Solo cambia la etiqueta;
    nunca convierte una empresa no verificada en verificada."""
    mechanism, separator, rest = evidence.partition("|")
    if not mechanism.startswith(INTERMEDIATE_EVIDENCE):
        return None
    name = normalizar(official_trade_name or "")
    if len(name) >= 4 and f" {name} " in f" {normalizar(_page_text(body))} ":
        return "nombre_comercial_sri_en_pagina" + separator + rest
    return None


def _redirect_target(error: urllib.error.HTTPError, domain: str) -> str | None:
    """Host HTTPS distinto al que apunta una redirección entre sitios, si es un dominio público."""
    location = error.headers.get("Location") if error.headers else None
    if not location:
        return None
    target = urlparse(urljoin(f"https://{domain}/", location))
    host = (target.hostname or "").lower()
    if (
        target.scheme != "https"
        or target.port not in (None, 443)
        or not valid_domain(host)
        or host.removeprefix("www.") == domain.removeprefix("www.")
        or host.removeprefix("www.").endswith(_NON_COMPANY_REDIRECT_HOSTS)
    ):
        return None
    return host


def _queue_variant(queue, visited, domain, source, hopped, kind) -> None:
    """Reintenta una vez con o sin `www` cuando el dominio declarado no se alcanza."""
    variant = alternate_host(domain)
    if not hopped and kind in VARIANT_FAILURES and variant not in visited:
        queue.append((variant, f"{source}|variante_www_desde:{domain}", True))


def discover_and_validate_domain(
    razon_social: str,
    ruc: str,
    throttle: DomainThrottle,
    candidates: dict[str, str],
    *,
    brand: str = "",
    official_trade_name: str = "",
    destination: Path | None = None,
) -> dict:
    """Prueba cada candidato (portada); clasifica el primero verificado o el mejor ambiguo.

    Una redirección entre sitios se sigue una sola vez y el destino debe superar la misma
    verificación de identidad. Si la portada no basta, se consultan hasta tres páginas del
    mismo sitio (contacto, legal, nosotros) enlazadas desde ella."""
    from etl.procesamiento.company_profiles import extract_links

    attempts: list[dict] = []
    best: dict = {"dominio": None, "estado": "no_encontrado", "evidencia": "sin_candidatos"}
    if len({c.removeprefix("www.") for c in candidates}) > MAX_CANDIDATES:
        return {**best, "estado": "ambiguo", "evidencia": "varios_dominios", "intentos": []}

    def judge(page_text: str, surface: str = "", host: str = "") -> tuple[str, str]:
        estado, evidencia = classify_domain_evidence(razon_social, ruc, page_text)
        for candidate_brand, evidence_name in (
            (official_trade_name, "nombre_comercial_sri_en_pagina"),
            (brand, "marca_documentada_en_pagina"),
        ):
            normalized_brand = normalizar(candidate_brand)
            if (
                estado != "verificado"
                and not evidencia.startswith("ruc_distinto_en_pagina:")
                and len(normalized_brand) >= 4
                and f" {normalized_brand} " in f" {normalizar(page_text)} "
            ):
                estado, evidencia = "verificado", evidence_name
        # La evidencia intermedia solo se usa si ninguna evidencia más fuerte verificó la página.
        if estado == "ambiguo" and evidencia.startswith("token_parcial_en_pagina"):
            tier = _distinctive_name_evidence(razon_social, page_text, surface, host)
            if tier:
                return "verificado", tier
        return estado, evidencia

    unique: dict[str, str] = {}
    for candidate in candidates:
        unique.setdefault(candidate.removeprefix("www."), candidate)
    chosen = {unique[key]: candidates[unique[key]] for key in unique}
    multiple = len(chosen) > 1
    queue = [(domain, source, False) for domain, source in chosen.items()]
    visited: set[str] = set()
    verified: list[dict] = []
    while queue:
        domain, source, hopped = queue.pop(0)
        if domain in visited:
            continue
        visited.add(domain)

        throttle.wait(domain, None)
        parser = read_robots(domain)
        url = f"https://{domain}/"
        if not parser.can_fetch(USER_AGENT, url):
            if parser.failure is None:
                attempts.append(
                    {
                        "dominio": domain,
                        "estado": "no_encontrado",
                        "evidencia": "bloqueado_por_robots",
                    }
                )
            else:
                _queue_variant(queue, visited, domain, source, hopped, parser.failure)
                attempts.append(
                    {
                        "dominio": domain,
                        "estado": "no_encontrado",
                        "evidencia": f"robots_no_disponible:{parser.failure}",
                    }
                )
            continue
        throttle.wait(domain, robots_delay(parser))
        try:
            status, body, content_type = fetch(url)
        except urllib.error.HTTPError as error:
            target = _redirect_target(error, domain) if error.code in _REDIRECT_CODES else None
            if target and not hopped:
                attempts.append(
                    {"dominio": domain, "estado": "redirigido", "evidencia": f"redirige_a:{target}"}
                )
                queue.append((target, f"{source}|redirigido_desde:{domain}", True))
            else:
                attempts.append(
                    {"dominio": domain, "estado": "no_encontrado", "evidencia": f"error:{error}"}
                )
            continue
        except (urllib.error.URLError, OSError, ValueError) as error:
            _queue_variant(queue, visited, domain, source, hopped, network_error_kind(error))
            attempts.append(
                {"dominio": domain, "estado": "no_encontrado", "evidencia": f"error:{error}"}
            )
            continue
        if status != 200:
            attempts.append(
                {"dominio": domain, "estado": "no_encontrado", "evidencia": f"http_{status}"}
            )
            continue
        if content_type.split(";")[0].lower() != "text/html":
            attempts.append({"dominio": domain, "evidencia": "respuesta_no_html"})
            continue
        estado, evidencia = judge(_page_text(body), identity_surface(body), domain)
        if estado != "verificado" and not evidencia.startswith(
            ("ruc_distinto_en_pagina:", "sin_contenido")
        ):
            seen = {url}
            for link, category in identity_links(
                extract_links(body, page_url=url), domain, exclude=seen, limit=IDENTITY_PAGES
            ):
                if not parser.can_fetch(USER_AGENT, link):
                    continue
                throttle.wait(domain, robots_delay(parser))
                try:
                    inner_status, inner, inner_type = fetch(link)
                except (urllib.error.URLError, OSError, ValueError):
                    continue
                if inner_status != 200 or inner_type.split(";")[0].lower() != "text/html":
                    continue
                inner_estado, inner_evidencia = judge(
                    _page_text(inner), identity_surface(inner), domain
                )
                if inner_estado == "verificado":
                    estado, evidencia = "verificado", f"{inner_evidencia}_interior:{category}"
                    break
                if inner_evidencia.startswith("ruc_distinto_en_pagina:"):
                    estado, evidencia = "ambiguo", inner_evidencia
                    break
        evidencia = f"{evidencia}|{source}"
        attempts.append({"dominio": domain, "estado": estado, "evidencia": evidencia})
        if estado == "verificado":
            page = save_page(destination, domain, url, body, content_type) if destination else None
            found = {"portada": page, "dominio": domain, "estado": estado, "evidencia": evidencia}
            if not multiple:
                return {**found, "intentos": attempts}
            verified.append(found)
            continue
        if estado == "ambiguo" and best["estado"] != "ambiguo":
            best = {"dominio": domain, "estado": estado, "evidencia": evidencia}
    if multiple:
        # Cada dominio declarado se verifica por separado; solo uno que verifica es aceptable.
        if len(verified) == 1:
            only = verified[0]
            note = f"|candidatos_descartados:{len(chosen) - 1}"
            return {**only, "evidencia": only["evidencia"] + note, "intentos": attempts}
        reason = "varios_dominios_verificados" if verified else "varios_dominios"
        return {"dominio": None, "estado": "ambiguo", "evidencia": reason, "intentos": attempts}
    if attempts and best["estado"] == "no_encontrado":
        best["evidencia"] = attempts[-1]["evidencia"]
    return {**best, "intentos": attempts}


def save_page(folder, domain, url, body, content_type):
    digest = sha256_bytes(body)
    path = folder / domain / f"{digest}.html"
    reused = path.exists()
    if not reused:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    elif sha256_bytes(path.read_bytes()) != digest:
        raise ValueError("Captura alterada")
    return dict(
        url=url,
        status=200,
        content_type=content_type,
        sha256=digest,
        path=str(path),
        fecha_captura=_now_iso(),
        reused=reused,
    )


def capture_domain(target: VerifiedDomain, destino: Path, throttle: DomainThrottle) -> dict:
    """Fetch the allowed pages for one verified domain; store raw HTML content-addressed."""
    if not valid_domain(target.dominio):
        raise ValueError("Dominio no válido")
    if target.portada:
        page = target.portada
        path = destino / target.dominio / (page["sha256"] + ".html")
        if (
            path != Path(page["path"])
            or page["url"] != f"https://{target.dominio}/"
            or sha256_bytes(path.read_bytes()) != page["sha256"]
        ):
            raise ValueError("Portada no corresponde al dominio o hash")
    throttle.wait(target.dominio, None)
    parser = read_robots(target.dominio)
    delay = robots_delay(parser)
    home_url = f"https://{target.dominio}/"
    captured = [target.portada] if target.portada else []
    home_body = None
    if target.portada:
        home_body = Path(target.portada["path"]).read_bytes()
    elif parser.can_fetch(USER_AGENT, home_url):
        throttle.wait(target.dominio, delay)
        home = _capture_page(destino, target.dominio, home_url, throttle, delay)
        captured.append(home)
        if home.get("path"):
            home_body = Path(home["path"]).read_bytes()
    if home_body is not None:
        try:
            captured.extend(
                crawl_interior(
                    target.dominio,
                    home_url,
                    home_body,
                    parser,
                    destino,
                    throttle,
                    delay,
                    max_pages=(
                        SLOW_SITE_PAGES if (delay or 0) > MAX_CRAWL_DELAY else MAX_PAGES_PER_DOMAIN
                    ),
                )
            )
        except Exception as error:  # noqa: BLE001
            # Se conserva la portada y se registra por qué no se rastreó el interior.
            reason = f"rastreo_interior:{type(error).__name__}:{str(error)[:80]}"
            captured.append({"url": home_url, "status": None, "error": reason})
    return {
        "expediente": target.expediente,
        "ruc_referencia": target.ruc_referencia,
        "nombre": target.nombre,
        "dominio": target.dominio,
        "estrategia": CRAWL_STRATEGY,
        "paginas": captured,
    }


def _capture_page(destino: Path, domain: str, url: str, throttle, delay) -> dict:
    """Descarga una página HTML y la guarda por hash. Los errores se registran, no se ocultan."""
    try:
        status, body, content_type = fetch(url)
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"url": url, "status": None, "error": str(error)}
    if status != 200 or content_type.split(";")[0].lower() != "text/html":
        return {"url": url, "status": status, "error": "respuesta_no_html"}
    return save_page(destino, domain, url, body, content_type)


def crawl_interior(
    domain: str,
    home_url: str,
    home_body: bytes,
    parser,
    destino: Path,
    throttle: DomainThrottle,
    delay: float | None,
    *,
    max_pages: int = MAX_PAGES_PER_DOMAIN,
) -> list[dict]:
    """Páginas interiores alcanzadas por enlaces reales: profundidad máxima 2, una por categoría.

    El nivel 1 sale de la portada. El nivel 2 solo sale de las páginas "nosotros" o
    "misión/visión", para historia, valores y contacto. Si la portada no ofrece enlaces
    útiles, se usan las rutas del sitemap con las mismas palabras clave.
    """
    from etl.procesamiento.company_profiles import extract_links

    captured: list[dict] = []
    seen = {home_url}
    budget = max_pages - 1

    def follow(selection, depth, origin):
        nonlocal budget
        for url, category in selection:
            if budget <= 0:
                return
            if url in seen or not parser.can_fetch(USER_AGENT, url):
                continue
            seen.add(url)
            throttle.wait(domain, delay)
            page = _capture_page(destino, domain, url, throttle, delay)
            page |= {"categoria": category, "profundidad": depth, "origen": origin}
            captured.append(page)
            budget -= 1

    links = extract_links(home_body, page_url=home_url)
    first = select_interior_links(
        links,
        domain,
        categories=_INTERIOR_CATEGORIES,
        exclude=seen,
        limit=budget,
        per_category=LINKS_PER_CATEGORY,
    )
    follow(first, 1, home_url)

    def covered_categories() -> set[str]:
        return {p["categoria"] for p in captured if p.get("status") == 200}

    # Profundidad 2: cualquier página interior capturada puede ofrecer el enlace de una categoría
    # que aún falta (por ejemplo, "misión y visión" dentro de "nosotros" o de "empresa").
    if MAX_CRAWL_DEPTH >= 2:
        for parent in list(captured):
            missing = [c for c in _INTERIOR_CATEGORIES if c not in covered_categories()]
            if not missing or budget <= 0:
                break
            if not parent.get("path") or parent.get("status") != 200:
                continue
            inner = extract_links(Path(parent["path"]).read_bytes(), page_url=parent["url"])
            follow(
                select_interior_links(
                    inner, domain, categories=missing, exclude=seen, limit=budget
                ),
                2,
                parent["url"],
            )
    # El sitemap completa lo que los enlaces no ofrecieron. Nunca se adivinan rutas.
    missing = [c for c in _INTERIOR_CATEGORIES if c not in covered_categories()]
    if missing and budget > 0:
        mapped = [
            (url, classify_link(url, ""))
            for url in discover_pages(domain, parser)[1:]
            if url not in seen
        ]
        follow([(u, c) for u, c in mapped if c in missing][:budget], 1, "sitemap")
    return captured


def capture_pilot(targets: list[VerifiedDomain], destino: Path) -> list[dict]:
    throttle = DomainThrottle()
    if len({target.dominio for target in targets}) != len(targets):
        raise ValueError("Dominio compartido pendiente de revisión")
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_DOMAINS) as pool:
        return list(pool.map(lambda t: capture_domain(t, destino, throttle), targets))


def discover_pilot_domains(
    companies: list[dict],
    sources: dict,
    destination: Path | None = None,
    shared_sources: dict | None = None,
) -> list[dict]:
    """`companies`: dicts con expediente/ruc_referencia/nombre; añade el resultado del discovery."""
    owners = {}
    for ruc, domains in (shared_sources or sources).items():
        for raw_domain in domains:
            domain = raw_domain.lower().removeprefix("www.")
            if domain in owners and owners[domain] != ruc:
                owners[domain] = None
                continue
            owners[domain] = ruc

    def discover(c):
        ruc = c["ruc_referencia"]
        candidates = sources.get(ruc, {})
        if any(owners[d.lower().removeprefix("www.")] is None for d in candidates):
            return dict(dominio=None, estado="ambiguo", evidencia="dominio_compartido", intentos=[])
        if c.get("rechazo"):
            return dict(dominio=None, estado="no_encontrado", evidencia=c["rechazo"], intentos=[])
        if c.get("previo") and len(candidates) == 1:
            cached = c["previo"]
            host = cached["dominio"]
            if host in candidates and cached["evidencia"].endswith("|" + candidates[host]):
                return cached
        try:
            return discover_and_validate_domain(
                c["nombre"],
                ruc,
                throttle,
                candidates,
                brand=c.get("marca", ""),
                official_trade_name=c.get("nombre_comercial_sri", ""),
                destination=destination,
            )
        except Exception as error:  # noqa: BLE001
            # Un sitio con HTML o enlaces inesperados no debe detener a las demás empresas.
            reason = f"error:inesperado:{type(error).__name__}:{str(error)[:80]}"
            return dict(dominio=None, estado="no_encontrado", evidencia=reason, intentos=[])

    throttle = DomainThrottle()
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_DOMAINS) as pool:
        results = list(pool.map(discover, companies))
    return [{**company, **result} for company, result in zip(companies, results, strict=True)]


def load_company_directory(connection, path: Path, companies: list[dict]) -> int:
    """Import only company attributes for matching SCVS expediente and RUC."""
    import hashlib
    import json

    from python_calamine import CalamineWorkbook

    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    identities = {(str(c["expediente"]), c["ruc_referencia"]) for c in companies}
    with CalamineWorkbook.from_path(str(path)) as workbook:
        rows = workbook.get_sheet_by_name("Companias").iter_rows()
        _, _, count, updated, headers = (next(rows) for _ in range(5))
        if headers[1:5] != ["EXPEDIENTE", "RUC", "NOMBRE", "SITUACIÓN LEGAL"] or headers[9:12] != [
            "PROVINCIA",
            "CANTÓN",
            "CIUDAD",
        ]:
            raise ValueError("Encabezado inesperado en directorio SCVS")
        if headers[12:17] != ["CALLE", "NÚMERO", "INTERSECCIÓN", "BARRIO", "TELÉFONO"]:
            raise ValueError("Campos de contacto inesperados en directorio SCVS")
        day = datetime.strptime(updated[0].split(": ", 1)[1], "%d/%m/%Y %H:%M:%S").date()
        payload = []
        seen = 0
        for row in rows:
            seen += 1
            if (row[1], row[2]) not in identities:
                continue
            data = dict(
                estado_societario=row[4] or None,
                tipo=row[6] or None,
                provincia=row[9] or None,
                canton=row[10] or None,
                ciudad=row[11] or None,
                telefono=str(row[16]).strip() if row[16] else None,
                direccion={
                    "calle": row[12] or None,
                    "numero": row[13] or None,
                    "interseccion": row[14] or None,
                    "barrio": row[15] or None,
                },
                origen="https://mercadodevalores.supercias.gob.ec/reportes/excel/directorio_companias.xlsx",
            )
            payload.append(
                dict(
                    key=row[1],
                    ruc=row[2],
                    day=day.isoformat(),
                    data=json.dumps(data),
                    file=path.name,
                    digest=digest,
                )
            )
    if (
        seen != int(count[0].split(": ")[1])
        or not payload
        or len({r["key"] for r in payload}) != len(payload)
    ):
        raise ValueError("Directorio SCVS incompleto o ambiguo")
    connection.execute(
        text("""
        INSERT INTO public.registro_empresa_fuente AS old
        (fuente,clave,expediente,ruc,periodo,datos,archivo_origen,archivo_sha256,
         transform_version,licencia,cobertura)
        VALUES ('scvs',cast(:key as text),cast(:key as bigint),:ruc,:day,
                cast(:data as jsonb),:file,:digest,
                2,'no_verificada','directorio_societario')
        ON CONFLICT (fuente,clave) DO UPDATE SET datos=excluded.datos,
          archivo_sha256=excluded.archivo_sha256, archivo_origen=excluded.archivo_origen,
          periodo=excluded.periodo,ruc=excluded.ruc,
          transform_version=excluded.transform_version, actualizado_en=now()
        WHERE (old.archivo_sha256,old.transform_version) IS DISTINCT FROM
              (excluded.archivo_sha256,excluded.transform_version)
          AND old.periodo <= excluded.periodo
    """),
        payload,
    )
    return len(payload)


def publish_discovery(connection, results):
    """Persist current status independently of any last successful extraction."""
    import json

    connection.execute(
        text("""
        INSERT INTO public.perfil_empresa AS old
        (expediente,ruc_referencia,dominio,estado_descubrimiento,evidencia_descubrimiento,
        estado_verificacion,content_sha256,capturado_en,sitio_web)
        SELECT expediente,ruc_referencia,dominio,estado,evidencia,'sin_evidencia',digest,
               CASE WHEN estado='verificado' THEN now() END,
               CASE WHEN estado='verificado' THEN 'https://' || dominio || '/' END
        FROM jsonb_to_recordset(cast(:rows as jsonb))
        AS x(expediente bigint,ruc_referencia text,dominio text,estado text,
             evidencia text,digest text)
        ON CONFLICT (expediente) DO UPDATE SET
        dominio=coalesce(old.dominio,excluded.dominio),
        capturado_en=CASE WHEN excluded.estado_descubrimiento='verificado'
                         THEN coalesce(old.capturado_en, now()) ELSE old.capturado_en END,
        sitio_web=CASE WHEN excluded.estado_descubrimiento='verificado'
                           AND (old.dominio IS NULL OR old.dominio=excluded.dominio)
                      THEN 'https://' || excluded.dominio || '/' ELSE old.sitio_web END,
        estado_descubrimiento=CASE WHEN excluded.estado_descubrimiento='verificado'
             AND old.dominio IS NOT NULL AND old.dominio<>excluded.dominio
             THEN 'pendiente_revision' ELSE excluded.estado_descubrimiento END,
        evidencia_descubrimiento=excluded.evidencia_descubrimiento,actualizado_en=now()
        WHERE old.ruc_referencia=excluded.ruc_referencia AND
        (old.estado_descubrimiento,old.evidencia_descubrimiento,old.dominio) IS DISTINCT FROM
        (excluded.estado_descubrimiento,excluded.evidencia_descubrimiento,
         coalesce(excluded.dominio,old.dominio))
    """),
        {
            "rows": json.dumps(
                [
                    dict(
                        expediente=r["expediente"],
                        ruc_referencia=r["ruc_referencia"],
                        dominio=r.get("dominio"),
                        estado=r["estado"],
                        evidencia=r["evidencia"],
                        digest=sha256_bytes(r["evidencia"].encode()),
                    )
                    for r in results
                ]
            )
        },
    )


def declared_domains(companies, tourism: Path):
    """Exact SRI trade names that are hosts and RUC-matched official website fields."""
    from python_calamine import CalamineWorkbook

    candidates = {}
    members = {c["ruc_referencia"] for c in companies}

    def add(ruc, value, source):
        if not isinstance(value, str):
            return
        raw = value.strip().lower()
        if not raw or "@" in raw:
            return
        try:
            url = urlparse(raw if "://" in raw else "https://" + raw)
        except ValueError:
            return
        if url.scheme not in ("https", "http") or not valid_domain(url.netloc):
            return
        host = url.netloc.removeprefix("www.")
        if host in {"facebook.com", "instagram.com", "twitter.com", "google.com", "gmail.com"}:
            return
        candidates.setdefault(ruc, {})[host] = source

    for company in companies:
        name = company.get("nombre_comercial_sri", "").lower()
        if name.endswith((".ec", ".com", ".net", ".org")):
            add(company["ruc_referencia"], name, "sri_nombre_comercial")
    if tourism.is_file():
        with CalamineWorkbook.from_path(str(tourism)) as book:
            rows = book.get_sheet_by_index(0).iter_rows()
            header = next(rows)
            if header[0] != "RUC" or header[18] != "Dirección Web":
                raise ValueError("Catastro turístico sin RUC o web")
            for row in rows:
                if row[0] in members:
                    add(
                        row[0],
                        row[18],
                        "https://www.datosabiertos.gob.ec/dataset/catastro-turistico-total",
                    )
    return candidates
