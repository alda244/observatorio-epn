"""Vigilancia de fuentes: archivos nuevos o modificados, integridad, frescura y calidad.

No reprocesa nada: informa qué cambió y qué está desactualizado para que una persona autorice
el DAG que corresponda. El SHA-256 solo se recalcula cuando cambian el tamaño o la fecha de un
archivo, de modo que la vigilancia diaria no relee los paquetes grandes."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

# Días entre publicaciones según la frecuencia real de cada fuente; un margen del 20 % evita
# alertas por retrasos menores del emisor.
FREQUENCY_DAYS = {
    "scvs": 31,  # directorio de compañías mensual; ranking anual con actualizaciones
    "sri": 31,  # catastro de RUC mensual
    "sercop": 31,  # datos abiertos OCDS mensuales
    "proecuador": 31,
    "inec": 366,  # REEM y ENESEM anuales
    "bce": 92,  # cuentas nacionales trimestrales
    "reguladores": 92,
}
IGNORED = {"MANIFEST.csv", "README.md"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def scan_files(root: Path, previous: dict[str, dict]) -> tuple[dict[str, dict], dict[str, list]]:
    """Estado actual de los archivos y cambios frente al estado anterior."""
    state: dict[str, dict] = {}
    changes: dict[str, list] = {"nuevos": [], "modificados": [], "eliminados": []}
    for path in sorted(p for p in root.rglob("*") if p.is_file() and p.name not in IGNORED):
        key = path.relative_to(root).as_posix()
        stat = path.stat()
        old = previous.get(key)
        if old and old["size"] == stat.st_size and old["mtime"] == stat.st_mtime_ns:
            state[key] = old
            continue
        digest = _sha256(path)
        state[key] = {"size": stat.st_size, "mtime": stat.st_mtime_ns, "sha256": digest}
        if old is None:
            changes["nuevos"].append(key)
        elif old["sha256"] != digest:
            changes["modificados"].append(key)
    changes["eliminados"] = sorted(set(previous) - set(state))
    return state, changes


def manifest_integrity(manifest: list[dict], state: dict[str, dict]) -> list[dict]:
    """Archivos registrados en MANIFEST.csv que faltan o cuyo SHA-256 ya no coincide."""
    issues = []
    for row in manifest:
        if "eliminado" in (row.get("nota") or "").lower():
            continue  # retiro documentado y autorizado en el propio manifiesto
        current = state.get(row["archivo"])
        if current is None:
            issues.append({"archivo": row["archivo"], "problema": "falta"})
        elif row.get("sha256") and current["sha256"] != row["sha256"]:
            issues.append({"archivo": row["archivo"], "problema": "sha256_distinto"})
    return issues


def freshness(state: dict[str, dict], manifest: list[dict], today: date) -> dict[str, dict]:
    """Antigüedad de la descarga más reciente de cada fuente frente a su frecuencia."""
    newest: dict[str, date] = {}
    for row in manifest:
        source = row["archivo"].split("/", 1)[0]
        try:
            downloaded = date.fromisoformat(row["fecha_descarga"])
        except (KeyError, ValueError):
            continue
        newest[source] = max(newest.get(source, downloaded), downloaded)
    for key, info in state.items():
        source = key.split("/", 1)[0]
        modified = date.fromtimestamp(info["mtime"] / 1e9)
        if source not in {r["archivo"].split("/", 1)[0] for r in manifest}:
            newest[source] = max(newest.get(source, modified), modified)
    result = {}
    for source, frequency in FREQUENCY_DAYS.items():
        if source not in newest:
            result[source] = {"estado": "sin_datos", "frecuencia_dias": frequency}
            continue
        age = (today - newest[source]).days
        result[source] = {
            "ultima_descarga": newest[source].isoformat(),
            "antiguedad_dias": age,
            "frecuencia_dias": frequency,
            "estado": "desactualizada" if age > frequency * 1.2 else "vigente",
        }
    return result


def quality_alerts(current: dict, previous: dict | None, *, tolerance: float = 0.05) -> list[dict]:
    """Caídas de cobertura o calidad mayores que la tolerancia frente a la ejecución anterior,
    y cualquier diferencia entre el descubrimiento y la base."""
    alerts = []
    if current.get("diferencias_csv_base"):
        alerts.append(
            {
                "nivel": "critico",
                "indicador": "diferencias_csv_base",
                "valor": current["diferencias_csv_base"],
            }
        )
    for name in ("empresas_cohorte", "sitios_verificados", "perfiles_ricos_o_completos"):
        before, now = (previous or {}).get(name), current.get(name)
        if before and now is not None and now < before * (1 - tolerance):
            alerts.append({"nivel": "critico", "indicador": name, "antes": before, "despues": now})
    return alerts
