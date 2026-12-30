"""Trámites del Estado registrados en gob.ec (MINTEL, CC BY; ficha
tramites-institucionales-registradoes-en-gob-ec del catálogo nacional).

La API pública (`/api/v1/tramites` y `/api/v1/instituciones`) no tiene filtros de fecha: se
recorre por páginas (`?page=N`, 250 trámites o 500 instituciones) hasta una página vacía. La
primera respuesta puede tardar más de un minuto. `robots.txt` no restringe `/api/`.

Minimización: al descargar se descartan los campos de contacto (`contacto_nombre`,
`contacto_telefono`, `contacto_correo`), que pueden identificar a servidores públicos, y los
textos HTML largos, de los que solo se conserva el número de requisitos y de pasos. Cada
descarga es una instantánea fechada; comparar instantáneas da altas, bajas y modificaciones.
La API no publica la fecha de creación de un trámite: `modificado` es la última modificación.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import statistics
import time
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

BASE = "https://www.gob.ec/api/v1/"
CONTACT = ("contacto_nombre", "contacto_telefono", "contacto_correo")
DATE = re.compile(r'datetime="(\d{4}-\d{2}-\d{2})')
ITEM = re.compile(r"<li\b|&lt;li", re.IGNORECASE)


def _count_items(html: str | None) -> int:
    return len(ITEM.findall(html or ""))


def minimize_procedure(raw: dict) -> dict:
    """Campos del trámite que usan los indicadores, sin contactos ni HTML largo."""
    modified = DATE.search(raw.get("modificado") or "")
    return {
        "tramite_id": raw.get("tramite_id"),
        "codigo": raw.get("codigo"),
        "nombre": raw.get("nombre"),
        "url": raw.get("url"),
        "institucion_id": raw.get("institucion_id"),
        "enlace_en_linea": bool((raw.get("tramite_enlinea_url") or "").strip()),
        "completo_en_linea": (raw.get("tramite_enlinea_completo") or "").strip() == "Sí",
        "costo": (raw.get("costo") or "").strip() == "Sí",
        "formularios": int(raw.get("formularios") or 0),
        "requisitos": _count_items(raw.get("requisitos_obligatorios")),
        "pasos": _count_items(raw.get("procedimiento")),
        "atencion_24_horas": "24 horas" in (raw.get("horario") or ""),
        "modificado": modified[1] if modified else None,
    }


def minimize_institution(raw: dict) -> dict:
    modified = DATE.search(raw.get("modificado") or "")
    return {
        "institucion_id": raw.get("institucion_id"),
        "institucion": " ".join((raw.get("institucion") or "").split()),
        "siglas": raw.get("siglas"),
        "url": raw.get("url"),
        "tipo": raw.get("tipo") or "Sin tipo",
        "sector": raw.get("sector") or "",
        "publicado": raw.get("publicado") == "Sí",
        "modificado": modified[1] if modified else None,
    }


def fetch_all(
    endpoint: str,
    get: Callable[[str], bytes],
    minimize: Callable[[dict], dict],
    delay: float = 2.0,
    max_pages: int = 400,
) -> tuple[list[dict], int]:
    """Recorre las páginas hasta la primera vacía, con una pausa entre solicitudes."""
    records, page = [], 0
    while page < max_pages:
        batch = json.loads(get(f"{BASE}{endpoint}?page={page}"))
        if not batch:
            return records, page
        records.extend(minimize(item) for item in batch)
        page += 1
        time.sleep(delay)
    raise RuntimeError(f"{endpoint}: más de {max_pages} páginas; revisar la paginación")


def write_snapshot(folder: Path, procedures: list[dict], institutions: list[dict]) -> dict:
    """Guarda la instantánea comprimida (orden estable por id) y su resumen con huellas."""
    folder.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name, rows, key in (("tramites", procedures, "tramite_id"),
                            ("instituciones", institutions, "institucion_id")):  # fmt: skip
        ordered = sorted(rows, key=lambda r: int(r[key] or 0))
        payload = "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in ordered)
        data = payload.encode("utf-8")
        with gzip.GzipFile(folder / f"{name}.jsonl.gz", "wb", mtime=0) as stream:
            stream.write(data)
        summary[name] = {"registros": len(ordered), "sha256_contenido": hashlib.sha256(data)
                         .hexdigest()}  # fmt: skip
    return summary


def read_snapshot(folder: Path, name: str) -> list[dict]:
    with gzip.open(folder / f"{name}.jsonl.gz", "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def snapshot_diff(before: list[dict], after: list[dict]) -> dict:
    old = {r["tramite_id"]: r for r in before}
    new = {r["tramite_id"]: r for r in after}
    changed = [k for k in new.keys() & old.keys() if new[k] != old[k]]
    return {"altas": len(new.keys() - old.keys()), "bajas": len(old.keys() - new.keys()),
            "modificados": len(changed)}  # fmt: skip


def _plain(text: str) -> str:
    value = unicodedata.normalize("NFKD", text.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", "".join(
        c for c in value if not unicodedata.combining(c))).split())  # fmt: skip


def _share(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def indicators(procedures: list[dict], institutions: list[dict]) -> dict:
    """Trámites por tipo de institución, disponibilidad digital, costo, carga y actualización."""
    by_id = {i["institucion_id"]: i for i in institutions}

    def block(rows: list[dict]) -> dict:
        return {
            "tramites": len(rows),
            "con_enlace_en_linea": _share(sum(r["enlace_en_linea"] for r in rows), len(rows)),
            "completos_en_linea": _share(sum(r["completo_en_linea"] for r in rows), len(rows)),
            "con_costo": _share(sum(r["costo"] for r in rows), len(rows)),
            "mediana_requisitos": statistics.median(r["requisitos"] for r in rows) if rows
            else None,
            "atencion_24_horas": _share(sum(r["atencion_24_horas"] for r in rows), len(rows)),
        }  # fmt: skip

    groups: dict[str, list[dict]] = defaultdict(list)
    per_institution: dict[str, list[dict]] = defaultdict(list)
    for row in procedures:
        institution = by_id.get(row["institucion_id"], {})
        groups[institution.get("tipo", "Sin institución")].append(row)
        per_institution[row["institucion_id"]].append(row)
    ranking = sorted(per_institution.items(), key=lambda kv: -len(kv[1]))
    years = Counter((r["modificado"] or "sin fecha")[:4] for r in procedures)
    return {
        "nacional": block(procedures),
        "por_tipo_institucion": {k: block(v) for k, v in sorted(groups.items())},
        "instituciones": {
            "registradas": len(institutions),
            "publicadas": sum(1 for i in institutions if i["publicado"]),
            "con_tramites": len(per_institution),
            "por_tipo": dict(Counter(i["tipo"] for i in institutions).most_common()),
        },
        "instituciones_con_mas_tramites": [
            {
                "institucion": by_id.get(k, {}).get("institucion", k),
                "tipo": by_id.get(k, {}).get("tipo"),
                **block(v),
            }
            for k, v in ranking[:15]
        ],  # fmt: skip
        "ultima_modificacion_por_anio": dict(sorted(years.items())),
    }


def match_cantons(institutions: list[dict], cantons: dict[str, str]) -> dict[str, str]:
    """Asocia instituciones municipales con códigos de cantón (`cantons`: código → nombre).

    1. El nombre del cantón aparece completo dentro del nombre de la institución (el más largo
       gana: «San Jacinto de Yaguachi» antes que «Jacinto»).
    2. Si no, el texto tras «cantón» o «municipal de(l)» está contenido en un único nombre de
       cantón («Pangui» → «El Pangui», «Chimbo» → «San José de Chimbo»)."""
    names = sorted(((_plain(n), c) for c, n in cantons.items()), key=lambda x: -len(x[0]))
    matched = {}
    for institution in institutions:
        if institution["tipo"] != "Municipal":
            continue
        text = _plain(institution["institucion"])
        hit = next((code for name, code in names if f" {name} " in f" {text} "), None)
        if hit is None:
            tail = re.search(
                r"(?:canton|municipal del canton|municipal de|municipal del) (.+)$", text
            )
            if tail and len(tail[1]) >= 4:
                options = {code for name, code in names if tail[1] in name}
                hit = options.pop() if len(options) == 1 else None
        if hit:
            matched[institution["institucion_id"]] = hit
    return matched
