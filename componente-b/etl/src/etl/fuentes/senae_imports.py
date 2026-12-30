"""Importaciones aduaneras del régimen general (SENAE, datos abiertos, CC BY), procesadas en flujo.

Cada CSV semestral (160–450 MB) se descarga y se agrega línea a línea sin guardarse: queda un
recibo con URL, bytes, SHA-256 calculado sobre el flujo, filas válidas e inválidas, y el agregado
por mes, capítulo arancelario (HS2), categoría de bienes TIC y país de origen. Un recibo existente
con el mismo tamaño declarado evita repetir la descarga. Los registros no identifican al
importador: el resultado es contexto nacional, sin vínculo con las empresas de la cohorte.

Bienes TIC: aproximación por partidas a la lista de bienes TIC de la OCDE (HS 2017), agrupada en
computadoras y periféricos, equipos de comunicación, electrónica de consumo, componentes
electrónicos y medios de almacenamiento.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import urllib.request
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

ICT_GOODS = {
    "computadoras_y_perifericos": ("8471", "847330", "844331", "844332", "852842", "852852",
                                   "852862"),
    "equipos_de_comunicacion": ("8517", "852550", "852560", "852910"),
    "electronica_de_consumo": ("8518", "8519", "8521", "8527", "852872", "852589"),
    "componentes_electronicos": ("8541", "8542", "8534", "853222", "853223", "853224"),
    "medios_de_almacenamiento": ("8523",),
}  # fmt: skip
_PREFIXES = sorted(((p, c) for c, ps in ICT_GOODS.items() for p in ps), key=lambda x: -len(x[0]))
VERSION = "senae-v2"


def comparable(regimen: str, estado: str, simplified: bool = False) -> bool:
    """Línea comparable con las estadísticas oficiales de importación: declaración con salida
    autorizada y, en el régimen general, importación a consumo (sin regímenes temporales,
    depósitos ni reimportaciones). En el simplificado basta la salida autorizada."""
    return estado.startswith("10-") and (simplified or regimen.startswith("10-"))


def ict_category(subpartida: str) -> str | None:
    return next((category for prefix, category in _PREFIXES if subpartida.startswith(prefix)),
                None)  # fmt: skip


def _number(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        return 0.0


def aggregate(lines, digest, simplified: bool = False) -> dict:
    """Agrega un CSV ya decodificado (iterable de líneas). El delimitador cambia entre ediciones
    (coma hasta 2021, «|» después) y se detecta en el encabezado."""
    import itertools

    lines = iter(lines)
    first = next(lines).lstrip("\ufeff")
    delimiter = "|" if first.count("|") > first.count(",") else ","
    reader = csv.reader(itertools.chain([first], lines), delimiter=delimiter)
    header = [h.strip() for h in next(reader)]
    index = {name: i for i, name in enumerate(header)}
    required = ("FEC_INGRESO", "SUBPARTIDA", "PAIS_ORIGEN", "FOB", "CIF", "PESO_NETO")
    missing = [c for c in required if c not in index]
    if missing:
        raise ValueError(f"columnas ausentes: {missing}")
    months: dict = defaultdict(lambda: [0, 0.0, 0.0])
    chapters: dict = defaultdict(lambda: [0, 0.0, 0.0])
    ict: dict = defaultdict(lambda: [0, 0.0, 0.0, 0.0])
    ict_countries: dict = defaultdict(lambda: [0, 0.0])
    regimes: dict = defaultdict(lambda: [0, 0.0])
    valid = invalid = kept = 0
    regime_at, state_at = index.get("REGIMEN"), index.get("ESTADO_DECLARACION")
    for row in reader:
        if len(row) != len(header):
            invalid += 1
            continue
        month = row[index["FEC_INGRESO"]][:7]
        code = row[index["SUBPARTIDA"]].strip()
        if len(month) != 7 or not code[:2].isdigit():
            invalid += 1
            continue
        valid += 1
        fob, cif = _number(row[index["FOB"]]), _number(row[index["CIF"]])
        regime = row[regime_at].strip() if regime_at is not None else ""
        state = row[state_at].strip() if state_at is not None else ""
        bucket = regimes[(month[:4], regime, state)]
        bucket[0] += 1
        bucket[1] += fob
        filterable = regime_at is not None and state_at is not None
        if filterable and not comparable(regime, state, simplified):
            continue
        kept += 1
        for bucket in (months[month], chapters[(month[:4], code[:2])]):
            bucket[0] += 1
            bucket[1] += fob
            bucket[2] += cif
        category = ict_category(code)
        if category:
            entry = ict[(month, category)]
            entry[0] += 1
            entry[1] += fob
            entry[2] += cif
            entry[3] += _number(row[index["PESO_NETO"]])
            country = ict_countries[(month[:4], category, row[index["PAIS_ORIGEN"]].strip())]
            country[0] += 1
            country[1] += fob
    return {
        "columnas": header, "filas_validas": valid, "filas_invalidas": invalid,
        "filas_comparables": kept,
        "por_regimen_y_estado": [{"anio": y, "regimen": r, "estado": e, "lineas": v[0],
                                  "fob": round(v[1], 2)}
                                 for (y, r, e), v in sorted(regimes.items())],
        "sha256": digest(),
        "por_mes": {m: dict(zip(("lineas", "fob", "cif"), v, strict=True))
                    for m, v in sorted(months.items())},
        "por_capitulo": [{"anio": y, "capitulo": c, "lineas": v[0], "fob": round(v[1], 2),
                          "cif": round(v[2], 2)} for (y, c), v in sorted(chapters.items())],
        "tic_por_mes": [{"mes": m, "categoria": c, "lineas": v[0], "fob": round(v[1], 2),
                         "cif": round(v[2], 2), "peso_neto_kg": round(v[3], 1)}
                        for (m, c), v in sorted(ict.items())],
        "tic_por_pais": [{"anio": y, "categoria": c, "pais": p, "lineas": v[0],
                          "fob": round(v[1], 2)} for (y, c, p), v in sorted(ict_countries.items())],
    }  # fmt: skip


class _HashingReader(io.RawIOBase):
    """Lee el cuerpo HTTP calculando SHA-256 y bytes sin guardarlo."""

    def __init__(self, stream) -> None:
        self.stream, self.sha, self.bytes = stream, hashlib.sha256(), 0

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        chunk = self.stream.read(len(buffer))
        self.sha.update(chunk)
        self.bytes += len(chunk)
        buffer[: len(chunk)] = chunk
        return len(chunk)


USER_AGENT = "ObservatorioEPN-Bot/0.1 (fines academicos)"


def process_resource(
    resource: dict, parts: Path, opener: Callable = urllib.request.urlopen,
    user_agent: str = USER_AGENT, simplified: bool = False,
) -> dict:  # fmt: skip
    """Descarga en flujo un recurso CSV del catálogo y guarda su agregado y recibo."""
    target = parts / f"{resource['id']}.json"
    if target.is_file():
        previous = json.loads(target.read_text(encoding="utf-8"))
        receipt = previous["recibo"]
        if (receipt.get("tamano_declarado"), receipt.get("version")) == (resource.get("size"),
                                                                          VERSION):  # fmt: skip
            return previous
    request = urllib.request.Request(resource["url"], headers={"User-Agent": user_agent})
    with opener(request, timeout=300) as response:  # noqa: S310
        raw = _HashingReader(response)
        text = io.TextIOWrapper(io.BufferedReader(raw, 1 << 20), encoding="utf-8",
                                errors="replace", newline="")  # fmt: skip
        result = aggregate(text, lambda: raw.sha.hexdigest(), simplified)
    result["recibo"] = {"recurso": resource["name"], "url": resource["url"], "bytes": raw.bytes,
                        "tamano_declarado": resource.get("size"), "sha256": result.pop("sha256"),
                        "guardado": False, "version": VERSION}  # fmt: skip
    parts.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    temp.replace(target)
    return result
