"""Company Profiles pilot: discovery, validation and capture, never a search engine.

Piloto autorizado (14-12-2026): 50 empresas, 10 por `categoria_referencia`
(TEC, G, C, M, K). Ampliado (14-12-2026, segunda vuelta) con descubrimiento
automatico de dominio: los candidatos salen solo de la razon social/nombre
comercial/RUC ya conocidos (nunca de un motor de busqueda), y cada uno se
clasifica con evidencia real -- `verificado` (RUC o nombre comercial
encontrado literalmente en la pagina), `ambiguo` (coincidencia parcial, pide
revision humana) o `no_encontrado` (sin candidato que responda o coincida).
Solo los casos `ambiguo`/`no_encontrado` requieren revision manual.

Reglas de captura, todas verificables en este archivo:
- `robots.txt` se lee y se respeta (`can_fetch`); si el sitio declara un
  `Crawl-delay` mayor a 3s, se usa ese valor en vez del minimo.
- Maximo `MAX_CONCURRENT_DOMAINS` dominios a la vez; dentro de un dominio,
  las paginas se piden una a la vez, nunca en paralelo.
- Las paginas candidatas salen del sitemap declarado en `robots.txt` (o
  `/sitemap.xml` por defecto), filtradas por palabras clave de "quienes
  somos"/"productos"/"servicios"; nunca se adivinan rutas al azar.
- El contenido se guarda por su SHA-256: una captura con el mismo hash que
  una anterior reutiliza el archivo ya guardado en vez de duplicarlo.
"""

from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
import urllib.robotparser
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree

from sqlalchemy import text

from etl.common import normalizar, partes_nombre, sha256_bytes, tokens_distintivos

DOMAIN_TLDS = (".com.ec", ".ec", ".com")
MAX_DOMAIN_CANDIDATES = 6

PILOT_PER_CATEGORY = 10
MIN_INTERVAL_SECONDS = 3.0
MAX_CRAWL_DELAY = 10.0
MAX_CONCURRENT_DOMAINS = 3
MAX_PAGES_PER_DOMAIN = 4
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
)


@dataclass(frozen=True)
class VerifiedDomain:
    expediente: int
    ruc_referencia: str
    nombre: str
    dominio: str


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
                               PARTITION BY categoria_referencia ORDER BY ventas DESC NULLS LAST
                           ) AS puesto
                    FROM public.gold_empresa
                    WHERE anio = :anio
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


class DomainThrottle:
    """One fetch in flight per domain, at least `min_interval` apart (or the site's own,
    capped at `max_interval` so a misdeclared robots.txt cannot stall the whole run)."""

    def __init__(
        self, min_interval: float = MIN_INTERVAL_SECONDS, max_interval: float = MAX_CRAWL_DELAY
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


def fetch(url: str) -> tuple[int, bytes, str]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
        body = response.read()
        content_type = response.headers.get("Content-Type", "")
        status = response.status
    return status, body, content_type


def read_robots(domain: str) -> urllib.robotparser.RobotFileParser:
    """Fetches robots.txt with our own bounded timeout; `RobotFileParser.read()` has none."""
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(f"https://{domain}/robots.txt")
    try:
        status, body, _ = fetch(f"https://{domain}/robots.txt")
    except (urllib.error.URLError, OSError, ValueError):
        parser.allow_all = True  # No robots.txt reachable: no declared rule either way.
        return parser
    if status == 200:
        parser.parse(body.decode("utf-8", errors="replace").splitlines())
    elif status in (401, 403):
        parser.disallow_all = True
    else:
        parser.allow_all = True
    return parser


def _sitemap_locations(domain: str, parser: urllib.robotparser.RobotFileParser) -> Iterable[str]:
    sitemaps = list(parser.site_maps() or []) or [f"https://{domain}/sitemap.xml"]
    sitemap_url = sitemaps[0]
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
        path = urlparse(url).path.lower()
        if any(hint in path for hint in _RELEVANT_PATH_HINTS):
            candidates.append(url)
        if len(candidates) >= MAX_PAGES_PER_DOMAIN:
            break
    seen = dict.fromkeys(candidates)
    return [u for u in seen if parser.can_fetch(USER_AGENT, u)]


def discover_candidate_domains(razon_social: str) -> list[str]:
    """Candidatos deterministas a partir de la razón social; nunca un motor de búsqueda."""
    _, comercial = partes_nombre(razon_social)
    tokens = tokens_distintivos(razon_social)
    slugs = []
    if comercial:
        slugs.append(comercial.replace(" ", ""))
    if tokens:
        slugs.append("".join(tokens[:2]))
    seen_slugs = list(dict.fromkeys(s.lower() for s in slugs if s))
    candidates = [f"{slug}{tld}" for slug in seen_slugs for tld in DOMAIN_TLDS]
    return candidates[:MAX_DOMAIN_CANDIDATES]


def classify_domain_evidence(razon_social: str, ruc: str, page_text: str) -> tuple[str, str]:
    """(estado, evidencia): verificado/ambiguo/no_encontrado, nunca se adivina a ciegas."""
    if not page_text:
        return "no_encontrado", "sin_contenido"
    if ruc and re.search(rf"\b{re.escape(ruc)}\b", page_text):
        return "verificado", "ruc_en_pagina"
    _, comercial = partes_nombre(razon_social)
    normalized_text = normalizar(page_text)
    if comercial and comercial in normalized_text:
        return "verificado", "nombre_comercial_en_pagina"
    tokens = tokens_distintivos(razon_social)
    hits = [t for t in tokens if t in normalized_text]
    if hits:
        return "ambiguo", "token_parcial_en_pagina:" + ",".join(hits[:3])
    return "no_encontrado", "sin_coincidencia"


def discover_and_validate_domain(razon_social: str, ruc: str, throttle: DomainThrottle) -> dict:
    """Prueba cada candidato (home page); clasifica el primero verificado o el mejor ambiguo."""
    attempts: list[dict] = []
    best: dict = {"dominio": None, "estado": "no_encontrado", "evidencia": "sin_candidatos"}
    for domain in discover_candidate_domains(razon_social):
        parser = read_robots(domain)
        url = f"https://{domain}/"
        if not parser.can_fetch(USER_AGENT, url):
            attempts.append(
                {"dominio": domain, "estado": "no_encontrado", "evidencia": "bloqueado_por_robots"}
            )
            continue
        throttle.wait(domain, float(parser.crawl_delay(USER_AGENT) or 0.0) or None)
        try:
            status, body, _ = fetch(url)
        except (urllib.error.URLError, OSError) as error:
            attempts.append(
                {"dominio": domain, "estado": "no_encontrado", "evidencia": f"error:{error}"}
            )
            continue
        if status != 200:
            attempts.append(
                {"dominio": domain, "estado": "no_encontrado", "evidencia": f"http_{status}"}
            )
            continue
        page_text = body.decode("utf-8", errors="replace")
        estado, evidencia = classify_domain_evidence(razon_social, ruc, page_text)
        attempts.append({"dominio": domain, "estado": estado, "evidencia": evidencia})
        if estado == "verificado":
            return {
                "dominio": domain,
                "estado": estado,
                "evidencia": evidencia,
                "intentos": attempts,
            }
        if estado == "ambiguo" and best["estado"] != "ambiguo":
            best = {"dominio": domain, "estado": estado, "evidencia": evidencia}
    return {**best, "intentos": attempts}


def capture_domain(target: VerifiedDomain, destino: Path, throttle: DomainThrottle) -> dict:
    """Fetch the allowed pages for one verified domain; store raw HTML content-addressed."""
    parser = read_robots(target.dominio)
    crawl_delay = parser.crawl_delay(USER_AGENT)
    pages = discover_pages(target.dominio, parser)
    captured = []
    for url in pages:
        throttle.wait(target.dominio, float(crawl_delay) if crawl_delay else None)
        try:
            status, body, content_type = fetch(url)
        except (urllib.error.URLError, OSError) as error:
            captured.append({"url": url, "status": None, "error": str(error)})
            continue
        digest = sha256_bytes(body)
        path = destino / target.dominio / f"{digest}.html"
        reused = path.exists()
        if not reused:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        captured.append(
            {
                "url": url,
                "status": status,
                "content_type": content_type,
                "sha256": digest,
                "path": str(path),
                "fecha_captura": _now_iso(),
                "reused": reused,
            }
        )
    return {
        "expediente": target.expediente,
        "ruc_referencia": target.ruc_referencia,
        "nombre": target.nombre,
        "dominio": target.dominio,
        "paginas": captured,
    }


def capture_pilot(targets: list[VerifiedDomain], destino: Path) -> list[dict]:
    throttle = DomainThrottle()
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_DOMAINS) as pool:
        return list(pool.map(lambda t: capture_domain(t, destino, throttle), targets))


def discover_pilot_domains(companies: list[dict]) -> list[dict]:
    """`companies`: dicts con expediente/ruc_referencia/nombre; añade el resultado del discovery."""
    throttle = DomainThrottle()
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_DOMAINS) as pool:
        results = list(
            pool.map(
                lambda c: discover_and_validate_domain(c["nombre"], c["ruc_referencia"], throttle),
                companies,
            )
        )
    return [{**company, **result} for company, result in zip(companies, results, strict=True)]
