"""Directorio de Exportadores (DIREX) de ProEcuador: sitio web que la empresa registró por RUC.

El directorio es público, su `robots.txt` responde 404 y solo se publica por HTTP. Se consulta una
vez por sector (21 solicitudes) con intervalo mínimo, y el listado completo se conserva con SHA-256
en `crudo/proecuador`. No declara licencia de redistribución, así que el listado no se publica: solo
sirve para proponer un dominio que luego se valida por el contenido del sitio de la empresa."""

from __future__ import annotations

import hashlib
import html
import json
import re
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

from etl.fuentes.company_profiles import INSECURE_SOURCE_ALLOWED, USER_AGENT
from etl.fuentes.sercop_websites import SOURCE_FIELDS, normalize_declared_url

BASE_URL = "http://sgrn.proecuadorb2b.com.ec/DIREX/Exportador/"
assert BASE_URL.startswith(INSECURE_SOURCE_ALLOWED["directorio_exportadores"])
MIN_INTERVAL_SECONDS = 3.0
MAX_AGE_DAYS = 7
_RESULT = re.compile(r'class="resultado"')


def _get(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
        return response.read().decode("utf-8", errors="replace")


def list_sectors(index_html: str) -> dict[str, str]:
    """{nombre: identificador} del selector de sectores del formulario de búsqueda."""
    select = re.search(r'<select[^>]*name="sector"[^>]*>(.*?)</select>', index_html, re.S)
    if not select:
        raise ValueError("DIREX sin selector de sector: cambió el formulario")
    return {
        html.unescape(name).strip(): ident
        for ident, name in re.findall(r'<option value="([0-9a-f-]{36})">([^<]+)', select[1])
    }


def parse_results(page: str, sector: str) -> list[dict]:
    """Empresas de una página de resultados. Los campos faltantes quedan vacíos, no inventados."""
    rows = []
    for block in _RESULT.split(page)[1:]:
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", block))).strip()
        ruc = re.search(r"RUC:\s*(\d{13})", text)
        name = re.search(r"Raz[oó]n Social:\s*(.*?)\s*Nombre Comercial:", text)
        trade = re.search(r"Nombre Comercial:\s*(.*?)\s*RUC:", text)
        phone = re.search(r"Telf\.:\s*([+\d() .-]{7,30})", text)
        if not ruc or not name:
            continue
        rows.append(
            {
                "sector": sector,
                "ruc": ruc[1],
                "razon_social": name[1].strip(),
                "nombre_comercial": trade[1].strip() if trade else "",
                "webs": [
                    html.unescape(href).strip()
                    for href in re.findall(r'<a [^>]*href="([^"]*)"', block, re.I)
                ],
                "telefono": phone[1].strip() if phone else "",
            }
        )
    return rows


def download_directory(destination: Path, *, force: bool = False, sleep=time.sleep) -> Path:
    """Descarga el listado por sector y lo guarda con huella. Reutiliza uno reciente."""
    destination.mkdir(parents=True, exist_ok=True)
    existing = sorted(destination.glob("direx_????????.json"))
    if existing and not force:
        age = datetime.now(UTC).timestamp() - existing[-1].stat().st_mtime
        if age < MAX_AGE_DAYS * 86400:
            return existing[-1]
    sectors = list_sectors(_get(BASE_URL + "Index"))
    rows = []
    for position, (name, ident) in enumerate(sorted(sectors.items())):
        if position:
            sleep(MIN_INTERVAL_SECONDS)
        page = _get(BASE_URL + "SearchResults?" + urlencode({"sector": ident, "query": ""}))
        rows += [r | {"sector_id": ident} for r in parse_results(page, name)]
    if not rows:
        raise ValueError("DIREX no devolvió empresas")
    payload = {
        "fuente": BASE_URL + "Index",
        "descargado": datetime.now(UTC).isoformat(timespec="seconds"),
        "licencia": "sin_declarar",
        "filas": rows,
    }
    body = json.dumps(payload, ensure_ascii=False, indent=1).encode()
    target = destination / f"direx_{datetime.now(UTC):%Y%m%d}.json"
    temp = target.with_suffix(".tmp")
    temp.write_bytes(body)
    temp.replace(target)
    target.with_suffix(".sha256").write_text(hashlib.sha256(body).hexdigest() + "\n")
    return target


def source_rows(companies: list[dict], directory: Path, existing=()) -> list[dict]:
    """Filas con el esquema de `dominios.csv`. Un host ya documentado para el RUC no se repite."""
    payload = json.loads(directory.read_text(encoding="utf-8"))
    documented: dict[str, set[str]] = {}
    for row in existing:
        host = normalize_declared_url(row.get("web_declarada") or "")
        if host:
            documented.setdefault(row["ruc_referencia"], set()).add(host.removeprefix("www."))
    by_ruc = {c["ruc_referencia"]: c for c in companies}
    rows = []
    for entry in payload["filas"]:
        company = by_ruc.get(entry["ruc"])
        if not company:
            continue
        for web in entry["webs"]:
            host = normalize_declared_url(web)
            if not host or host.removeprefix("www.") in documented.get(entry["ruc"], set()):
                continue
            documented.setdefault(entry["ruc"], set()).add(host.removeprefix("www."))
            rows.append(
                {
                    "expediente": company["expediente"],
                    "ruc_referencia": entry["ruc"],
                    "fuente": BASE_URL
                    + "SearchResults?"
                    + urlencode({"sector": entry["sector_id"], "query": ""}),
                    "captura_permitida": "si",
                    "nombre_comercial": "",
                    "web_declarada": f"https://{host}/",
                    "tipo_fuente": "directorio_exportadores",
                    "revision": "declarada_por_proveedor",
                }
            )
    assert all(set(r) == set(SOURCE_FIELDS) for r in rows)
    return rows
