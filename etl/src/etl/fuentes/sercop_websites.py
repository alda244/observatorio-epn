"""Sitios web declarados por proveedores en los registros OCDS de SERCOP.

El campo `contactPoint.url` de cada parte pertenece al proveedor y se publica bajo CC BY 3.0
Ecuador. Solo se recolecta para RUC de la cohorte, con intervalo mínimo, espera ante 429 y un
caché JSONL que permite reanudar. Un registro sin URL no demuestra que la empresa carezca de sitio.
"""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import time
import urllib.error
import urllib.request
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, urlparse
from zipfile import ZipFile

from etl.fuentes.company_profiles import USER_AGENT, valid_domain

RECORD_API = "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/api/record?ocid="
MIN_INTERVAL_SECONDS = 3.0
MAX_BACKOFF_SECONDS = 600.0
MAX_CONSECUTIVE_THROTTLES = 4
OCIDS_PER_COMPANY = 2
NOT_COMPANY_HOSTS = {
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "linkedin.com",
    "youtube.com",
    "google.com",
    "gmail.com",
    "hotmail.com",
    "outlook.com",
    "wa.me",
    "sercop.gob.ec",
    "compraspublicas.gob.ec",
}
SOURCE_FIELDS = [
    "expediente",
    "ruc_referencia",
    "fuente",
    "captura_permitida",
    "nombre_comercial",
    "web_declarada",
    "tipo_fuente",
    "revision",
]
_RUC_ID = re.compile(r"EC-RUC-(\d{13})(?:-\d+)?$")


class RateLimited(RuntimeError):
    """SERCOP siguió limitando después de esperar; la corrida se detiene y se reanuda luego."""


def supplier_processes(packages: Iterable[Path], rucs: set[str]) -> dict[str, list[str]]:
    """Hasta `OCIDS_PER_COMPANY` procesos recientes por RUC, desde los paquetes tabulares."""
    found: dict[str, list[str]] = {}
    for package in sorted(packages, reverse=True):
        year = package.stem.removeprefix("releases_")
        with ZipFile(package) as archive:
            with archive.open(f"suppliers_{year}.csv") as stream:
                rows = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
                for row in rows:
                    match = _RUC_ID.fullmatch(row["id"])
                    if not match or match[1] not in rucs:
                        continue
                    ocids = found.setdefault(match[1], [])
                    if len(ocids) < OCIDS_PER_COMPANY and row["ocid"] not in ocids:
                        ocids.append(row["ocid"])
    return found


def normalize_declared_url(value: str) -> str | None:
    """Host HTTPS de una URL declarada. Descarta correos, redes sociales y valores no públicos."""
    if not isinstance(value, str):
        return None
    raw = value.strip().lower()
    if not raw or "@" in raw or " " in raw:
        return None
    # Errores de tecleo del esquema (htpp://, htttp://) no cambian el host declarado.
    raw = re.sub(
        r"^ht{2,3}ps?(?=://)|^htpp?s?(?=://)",
        lambda m: "https" if m[0].endswith("s") else "http",
        raw,
    )
    try:
        parsed = urlparse(raw if "://" in raw else "https://" + raw)
        host = parsed.hostname or ""
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or port not in (None, 80, 443):
        return None
    if not valid_domain(host) or host.removeprefix("www.") in NOT_COMPANY_HOSTS:
        return None
    if any(host.removeprefix("www.").endswith("." + h) for h in NOT_COMPANY_HOSTS):
        return None
    return host


def declared_urls(record: dict, ruc: str) -> list[str]:
    """URLs `contactPoint.url` de las partes del RUC en un registro OCDS."""
    urls: dict[str, None] = {}
    for release in record.get("releases", []):
        for party in release.get("parties", []):
            identity = _RUC_ID.fullmatch(party.get("identifier", {}).get("id", ""))
            if identity and identity[1] == ruc:
                url = (party.get("contactPoint") or {}).get("url")
                if isinstance(url, str) and url.strip():
                    urls[url.strip()] = None
    return list(urls)


def fetch_record(ocid: str, *, sleep=time.sleep) -> dict:
    """Descarga un registro. Respeta Retry-After ante 429 y lanza RateLimited si persiste."""
    delay = MIN_INTERVAL_SECONDS * 4
    for _ in range(MAX_CONSECUTIVE_THROTTLES):
        request = urllib.request.Request(
            RECORD_API + quote(ocid),
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise
            retry_after = error.headers.get("Retry-After", "")
            wait = float(retry_after) if retry_after.isdigit() else delay
            sleep(min(max(wait, delay), MAX_BACKOFF_SECONDS))
            delay = min(delay * 2, MAX_BACKOFF_SECONDS)
    raise RateLimited(ocid)


BULK_KEY = "paquete_json"
DOWNLOAD_API = "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/download?type=json&year="


def ensure_json_packages(years: Iterable[int], destination: Path) -> list[Path]:
    """Reuse local archives; atomically download missing official JSON packages."""
    destination.mkdir(parents=True, exist_ok=True)
    paths = []
    for year in sorted(set(years)):
        if not 2015 <= year <= datetime.now(UTC).year:
            raise ValueError("Año SERCOP fuera de cobertura")
        target = destination / f"releases_{year}.zip"
        if not target.exists():
            if shutil.disk_usage(destination).free < 2_000_000_000:
                raise OSError("Espacio insuficiente para descargar SERCOP")
            request = urllib.request.Request(
                f"{DOWNLOAD_API}{year}&month=0&method=all",
                headers={"User-Agent": USER_AGENT},
            )
            partial = target.with_suffix(".part")
            total = 0
            with (
                urllib.request.urlopen(request, timeout=60) as response,
                partial.open("wb") as sink,
            ):
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > 1_000_000_000 or shutil.disk_usage(destination).free < 1_000_000_000:
                        raise OSError("Descarga excede presupuesto de almacenamiento")
                    sink.write(chunk)
            with ZipFile(partial) as archive:
                if f"releases_{year}.json" not in archive.namelist() or archive.testzip():
                    raise ValueError("Paquete JSON SERCOP incompleto")
            partial.replace(target)
        paths.append(target)
    return paths


def _json_objects(stream):
    """Objetos JSON de una lista publicada por líneas. Tolera varios objetos por línea."""
    decoder = json.JSONDecoder()
    for line in stream:
        text = line.decode("utf-8").strip().lstrip("[,").rstrip("],")
        position = 0
        while position < len(text):
            if text[position] in ", \t":
                position += 1
                continue
            obj, position = decoder.raw_decode(text, position)
            yield obj


def bulk_declared_urls(packages: Iterable[Path], rucs: set[str]) -> dict[str, dict[int, dict]]:
    """URLs declaradas por RUC desde los paquetes JSON anuales: {ruc: {año: {host: conteo}}}.

    Cada paquete es una lista JSON con un objeto de entrega por línea, que se lee en flujo."""
    found: dict[str, dict[int, dict]] = {}
    for package in sorted(packages):
        year = int(package.stem.removeprefix("releases_"))
        with ZipFile(package) as archive, archive.open(f"releases_{year}.json") as stream:
            for package_ in _json_objects(stream):
                for release in package_.get("releases", []):
                    for party in release.get("parties", []):
                        match = _RUC_ID.fullmatch(party.get("identifier", {}).get("id", ""))
                        if not match or match[1] not in rucs:
                            continue
                        host = normalize_declared_url((party.get("contactPoint") or {}).get("url"))
                        if host:
                            hosts = found.setdefault(match[1], {}).setdefault(year, {})
                            hosts[host] = hosts.get(host, 0) + 1
    return found


def dominant_hosts(by_year: dict[int, dict]) -> tuple[list[str], int]:
    """Host declarado con mayor frecuencia. Si otro lo iguala o supera la mitad, se conservan ambos
    para que el descubrimiento los marque ambiguos en lugar de elegir uno."""
    counts: dict[str, int] = {}
    for hosts in by_year.values():
        for host, count in hosts.items():
            key = host.removeprefix("www.")
            counts[key] = counts.get(key, 0) + count
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    top = ranked[0][1]
    return [h for h, c in ranked if c * 2 >= top], sum(counts.values())


def record_bulk(found: dict[str, dict[int, dict]], cache_path: Path) -> int:
    """Escribe en el caché una fila `con_url` por RUC, con el año más reciente como origen."""
    cache = load_cache(cache_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    added = 0
    with cache_path.open("a", encoding="utf-8") as sink:
        for ruc, by_year in sorted(found.items()):
            hosts, declarations = dominant_hosts(by_year)
            row = {
                "ruc": ruc,
                "ocid": BULK_KEY,
                "estado": "con_url",
                "urls": hosts,
                "declaraciones": declarations,
                "anio": max(by_year),
            }
            known = cache.get((ruc, BULK_KEY), {})
            if {k: known.get(k) for k in row} != row:
                row["fecha"] = datetime.now(UTC).isoformat(timespec="seconds")
                sink.write(json.dumps(row, ensure_ascii=False) + "\n")
                added += 1
    return added


def load_cache(path: Path) -> dict[tuple[str, str], dict]:
    cache: dict[tuple[str, str], dict] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                cache[(row["ruc"], row["ocid"])] = row
    return cache


def harvest(
    processes: dict[str, list[str]],
    cache_path: Path,
    *,
    max_requests: int,
    fetcher=fetch_record,
    sleep=time.sleep,
) -> dict:
    """Consulta procesos pendientes hasta `max_requests`. Detiene la búsqueda de un RUC al
    encontrar URL. Los errores no se cachean para poder reintentarlos."""
    cache = load_cache(cache_path)
    resolved = {ruc for (ruc, _), row in cache.items() if row["estado"] == "con_url"}
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    requests = errors = 0
    stopped = None
    with cache_path.open("a", encoding="utf-8") as sink:
        for ruc, ocids in processes.items():
            if ruc in resolved:
                continue
            for ocid in ocids:
                known = cache.get((ruc, ocid))
                if known and known["estado"] == "con_url":
                    break
                if known:
                    continue
                if requests >= max_requests:
                    stopped = "limite_de_solicitudes"
                    break
                if requests:
                    sleep(MIN_INTERVAL_SECONDS)
                requests += 1
                try:
                    record = fetcher(ocid)
                except RateLimited:
                    stopped = "limitado_por_origen"
                    break
                except (urllib.error.URLError, OSError, ValueError):
                    errors += 1
                    continue
                urls = declared_urls(record, ruc)
                row = {
                    "ruc": ruc,
                    "ocid": ocid,
                    "estado": "con_url" if urls else "sin_url",
                    "urls": urls,
                    "fecha": datetime.now(UTC).isoformat(timespec="seconds"),
                }
                sink.write(json.dumps(row, ensure_ascii=False) + "\n")
                sink.flush()
                cache[(ruc, ocid)] = row
                if urls:
                    break
            if stopped:
                break
    pending = sum(
        1
        for ruc, ocids in processes.items()
        if ruc not in resolved
        and not any(cache.get((ruc, o), {}).get("estado") == "con_url" for o in ocids)
        and any((ruc, o) not in cache for o in ocids)
    )
    return {
        "solicitudes": requests,
        "errores": errors,
        "detenido_por": stopped,
        "empresas_con_url": len({r for (r, _), v in cache.items() if v["estado"] == "con_url"}),
        "empresas_pendientes": pending,
    }


def source_rows(
    companies: list[dict], cache_path: Path, existing: Iterable[dict] = ()
) -> list[dict]:
    """Filas con el esquema de `dominios.csv`. Omite hosts ya documentados para el mismo RUC."""
    documented: dict[str, set[str]] = {}
    for row in existing:
        host = normalize_declared_url(row.get("web_declarada") or "")
        if host:
            documented.setdefault(row["ruc_referencia"], set()).add(host.removeprefix("www."))
    by_ruc = {c["ruc_referencia"]: c for c in companies}
    rows = []
    for (ruc, ocid), record in sorted(load_cache(cache_path).items()):
        company = by_ruc.get(ruc)
        if not company or record["estado"] != "con_url":
            continue
        for url in record["urls"]:
            host = normalize_declared_url(url)
            if not host or host.removeprefix("www.") in documented.get(ruc, set()):
                continue
            documented.setdefault(ruc, set()).add(host.removeprefix("www."))
            rows.append(
                {
                    "expediente": company["expediente"],
                    "ruc_referencia": ruc,
                    "fuente": (
                        f"{DOWNLOAD_API}{record['anio']}&month=0&method=all"
                        if ocid == BULK_KEY
                        else RECORD_API + quote(ocid)
                    ),
                    "captura_permitida": "si",
                    "nombre_comercial": "",
                    "web_declarada": f"https://{host}/",
                    "tipo_fuente": "contratacion_publica",
                    "revision": "declarada_por_proveedor",
                }
            )
    return rows
