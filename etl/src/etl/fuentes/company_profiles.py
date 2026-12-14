"""Company Profiles pilot: verified corporate websites, never a search engine.

Piloto autorizado (14-12-2026): 50 empresas, 10 por `categoria_referencia`
(TEC, G, C, M, K), sobre dominios que un humano ya verifico. Este modulo
nunca resuelve ni adivina un dominio -- recibe la lista ya verificada
(expediente, RUC, razon social, dominio) y solo entonces captura.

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

from etl.common import sha256_bytes

PILOT_PER_CATEGORY = 10
MIN_INTERVAL_SECONDS = 3.0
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
    """One fetch in flight per domain, at least `min_interval` apart (or the site's own)."""

    def __init__(self, min_interval: float = MIN_INTERVAL_SECONDS) -> None:
        self._min_interval = min_interval
        self._last_fetch: dict[str, float] = {}

    def wait(self, domain: str, crawl_delay: float | None) -> None:
        interval = max(self._min_interval, crawl_delay or 0.0)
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
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(f"https://{domain}/robots.txt")
    try:
        parser.read()
    except (urllib.error.URLError, OSError, ValueError):
        pass  # No robots.txt reachable: no declared rule, still rate-limited same as any site.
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
