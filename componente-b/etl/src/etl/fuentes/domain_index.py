"""Candidatos de dominio desde el índice público de Common Crawl (hosts .ec) y su emparejamiento.

El índice CDX de Common Crawl admite consultas programáticas (su robots.txt lo aclara). Se recorren
las páginas de `*.ec` de un rastreo y solo se guardan los hosts únicos de cada página en un caché
JSONL reanudable; no se descargan capturas. Un host es solo un **candidato**: se empareja con la
razón social o el nombre comercial por la etiqueta del dominio y el descubrimiento existente lo
acepta únicamente si el sitio muestra el RUC, la razón social o el nombre comercial (nunca por
parecido de nombres). Cubre dominios bajo .ec; los .com no se atribuyen a Ecuador por el nombre.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path
from urllib.parse import urlparse

from etl.common import normalizar

INDEX = "https://index.commoncrawl.org/{crawl}-index?url={pattern}&output=json"
PUBLIC_SUFFIXES = (".com.ec", ".net.ec", ".org.ec", ".info.ec", ".pro.ec", ".fin.ec", ".med.ec",
                   ".ec")  # fmt: skip
EXCLUDED_SUFFIXES = (".gob.ec", ".edu.ec", ".mil.ec")
# Palabras societarias o genéricas que no distinguen a una empresa en una etiqueta de dominio.
GENERIC = {
    "sa", "s", "a", "cia", "ltda", "cl", "sas", "compania", "corporacion", "corp", "grupo",
    "de", "del", "la", "las", "los", "el", "y", "e", "en", "ecuador", "ecuatoriana",
    "ecuatoriano", "industrial", "comercial", "servicios", "internacional", "inversiones",
    "empresa", "sociedad", "anonima", "limitada", "responsabilidad", "simplificada", "por",
    "acciones", "the", "and", "co", "ec", "holding", "nacional",
}  # fmt: skip
MIN_LABEL = 5


def _get(url: str, timeout: int = 180) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": "ObservatorioEPN-Bot/0.1 (fines academicos, Componente B)"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return response.read()


def page_count(crawl: str, pattern: str, get: Callable[[str], bytes] = _get) -> int:
    url = INDEX.format(crawl=crawl, pattern=pattern) + "&showNumPages=true"
    return int(json.loads(get(url))["pages"])


def hosts_in_page(body: bytes) -> set[str]:
    hosts = set()
    for line in body.splitlines():
        try:
            host = urlparse(json.loads(line)["url"]).hostname or ""
        except (ValueError, KeyError):
            continue
        host = host.lower().removeprefix("www.")
        if host.endswith(PUBLIC_SUFFIXES) and not host.endswith(EXCLUDED_SUFFIXES):
            hosts.add(host)
    return hosts


def harvest(
    crawl: str,
    pattern: str,
    cache: Path,
    get: Callable[[str], bytes] = _get,
    sleep: Callable[[float], None] = time.sleep,
    retries: int = 6,
    pause: float = 2.0,
) -> dict:
    """Recorre las páginas del índice; una página ya guardada no se vuelve a pedir."""
    done = {}
    if cache.is_file():
        for line in cache.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done[row["pagina"]] = row
    for attempt in range(retries):
        try:
            pages = page_count(crawl, pattern, get)
            break
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            sleep(min(120.0, pause * 2 ** (attempt + 2)))
    else:
        return {"paginas": None, "paginas_leidas": len(done), "fallidas": ["conteo"], "hosts": 0}
    failed = []
    with cache.open("a", encoding="utf-8") as out:
        for page in range(pages):
            if page in done:
                continue
            for attempt in range(retries):
                try:
                    body = get(INDEX.format(crawl=crawl, pattern=pattern) + f"&page={page}")
                    if body.lstrip().startswith(b"<"):
                        raise urllib.error.URLError("respuesta HTML del índice")
                    row = {"pagina": page, "rastreo": crawl, "hosts": sorted(hosts_in_page(body))}
                    out.write(json.dumps(row) + "\n")
                    out.flush()
                    done[page] = row
                    break
                except (urllib.error.URLError, TimeoutError, OSError):
                    sleep(min(120.0, pause * 2 ** (attempt + 2)))
            else:
                failed.append(page)
            sleep(pause)
    hosts = {h for row in done.values() for h in row["hosts"]}
    return {"paginas": pages, "paginas_leidas": len(done), "fallidas": failed,
            "hosts": len(hosts)}  # fmt: skip


def cached_hosts(cache: Path) -> set[str]:
    if not cache.is_file():
        return set()
    return {h for line in cache.read_text().splitlines() for h in json.loads(line)["hosts"]}


def label(host: str) -> str:
    """Etiqueta registrable: `acme` de `tienda.acme.com.ec`."""
    for suffix in sorted(PUBLIC_SUFFIXES, key=len, reverse=True):
        if host.endswith(suffix):
            return host[: -len(suffix)].rsplit(".", 1)[-1]
    return host.split(".")[0]


def name_keys(name: str) -> set[str]:
    """Claves de etiqueta derivadas de un nombre: palabras distintivas unidas, la primera
    distintiva larga y las iniciales de tres o más palabras. Solo sirven para proponer."""
    words = [w for w in re.split(r"[^a-z0-9]+", normalizar(name or "").lower()) if w]
    distinct = [w for w in words if w not in GENERIC]
    keys = set()
    if distinct:
        keys.add("".join(distinct))
        keys.add("-".join(distinct))
        if len(distinct[0]) >= 6:
            keys.add(distinct[0])
        if len(distinct) >= 2:
            keys.add("".join(distinct[:2]))
    if len(distinct) >= 3:
        keys.add("".join(w[0] for w in distinct))
    return {k for k in keys if len(k.replace("-", "")) >= MIN_LABEL}


def match_candidates(companies: Iterable[dict], hosts: set[str]) -> dict[str, dict[str, str]]:
    """{ruc: {host: clave}} con hosts cuya etiqueta coincide exactamente con una clave del nombre.

    Una clave que propone más de 3 empresas se descarta por poco distintiva."""
    by_label: dict[str, list[str]] = {}
    for host in hosts:
        by_label.setdefault(label(host), []).append(host)
    proposals: dict[str, list[tuple[str, str]]] = {}
    for company in companies:
        for name in (company.get("nombre"), company.get("nombre_comercial_sri")):
            for key in name_keys(name or ""):
                proposals.setdefault(key, []).append((company["ruc_referencia"], key))
    result: dict[str, dict[str, str]] = {}
    for key, owners in proposals.items():
        if key not in by_label or len({ruc for ruc, _ in owners}) > 3:
            continue
        for ruc, matched in owners:
            for host in sorted(by_label[key], key=len)[:2]:
                result.setdefault(ruc, {})[host] = matched
    return result


GRAPH = (
    "https://data.commoncrawl.org/projects/hyperlinkgraph/{graph}/domain/"
    "{graph}-domain-vertices.txt.gz"
)
NON_COMPANY = {"gob", "edu", "mil", "gov", "k12"}


def stream_ec_domains(graph: str, destination: Path, opener=urllib.request.urlopen) -> int:
    """Guarda (comprimidos) los dominios registrables .ec del grafo de dominios de Common Crawl.

    El archivo está ordenado por dominio invertido: se lee en flujo y se deja de leer al terminar
    el bloque `ec.`; no se guarda el resto (≈ 925 MB). Devuelve el número de dominios."""
    import gzip

    request = urllib.request.Request(
        GRAPH.format(graph=graph),
        headers={"User-Agent": "ObservatorioEPN-Bot/0.1 (fines academicos, Componente B)"},
    )
    count, seen = 0, False
    temp = destination.with_suffix(".tmp")
    with opener(request, timeout=600) as response, gzip.open(response, "rt") as lines:  # noqa: S310
        with gzip.open(temp, "wt", encoding="utf-8") as out:
            for line in lines:
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 2:
                    continue
                if parts[1].startswith("ec."):
                    seen = True
                    out.write(line)
                    count += 1
                elif seen:
                    break
    temp.replace(destination)
    return count


def company_domains(path: Path) -> set[str]:
    """Dominios .ec de uso empresarial posible (sin gob, edu, mil, gov ni k12)."""
    import gzip

    hosts = set()
    with gzip.open(path, "rt", encoding="utf-8") as lines:
        for line in lines:
            reversed_name = line.split("\t")[1].split(".")
            if len(reversed_name) >= 3 and reversed_name[1] in NON_COMPANY:
                continue
            hosts.add(".".join(reversed(reversed_name)))
    return hosts


def source_rows(
    companies: list[dict], matches: dict[str, dict[str, str]], graph: str
) -> list[dict]:
    """Filas con el esquema de las demás fuentes de dominio: candidato por nombre, no declarado."""
    by_ruc = {c["ruc_referencia"]: c for c in companies}
    rows = []
    for ruc, hosts in sorted(matches.items()):
        company = by_ruc[ruc]
        for host, key in sorted(hosts.items()):
            rows.append({
                "expediente": company["expediente"], "ruc_referencia": ruc,
                "fuente": GRAPH.format(graph=graph), "captura_permitida": "si",
                "nombre_comercial": "", "web_declarada": f"https://{host}/",
                "tipo_fuente": "indice_common_crawl", "revision": "candidato_por_nombre",
                "clave": key,
            })  # fmt: skip
    return rows
