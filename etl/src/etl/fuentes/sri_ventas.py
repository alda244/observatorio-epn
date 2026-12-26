"""Ventas y compras declaradas en el formulario 104 (IVA) del SRI, agregadas por mes y territorio.

Fuente: SRI, Datasets, «Ventas - Compras» (un CSV por año y un diccionario con dos ediciones).
Grano: año, mes, provincia, cantón y sector CIIU nivel 1. Son agregados territoriales y
sectoriales: no hay identificador de contribuyente ni separación entre personas naturales y
sociedades, así que nunca se reparten entre empresas ni se equiparan a ingresos de la SCVS.

Reglas de lectura:
- Columnas por nombre y validadas contra la edición del diccionario que corresponde al año
  («Hasta 2024» o «Desde 2025»); un esquema incompatible se rechaza con diagnóstico.
- Codificación y separador se detectan por archivo (BOM, UTF-8 o Latin-1; barra vertical o
  coma con comillas). Importes con coma decimal a enteros escalados a 10⁻⁴ (exactos); se
  conserva el texto original.
- `VENTAS_NETAS_TARIFA_12` se corresponde con `VENTAS_NETAS_TARIFA_GRAVADA` porque el
  diccionario les da la misma definición («tarifa diferente de cero»), no por el sufijo.
- La tarifa variable y la tarifa 5 % no se suman a la gravada por supuesto: la aditividad se
  mide fila a fila y se informa por año.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

SCALE = 10_000  # importes como enteros en diezmilésimas de dólar
KEYS = ("AÑO", "MES", "PROVINCIA", "CANTON", "CODIGO_SECTOR_N1")
EDITIONS = {"Hasta 2024": "DD-04-2021-V01", "Desde 2025": "DD-17-2025-V01"}
# Medida normalizada -> columnas aceptadas, justificadas por la definición del diccionario.
MEASURES = {
    "ventas_netas_tarifa_gravada": ("VENTAS_NETAS_TARIFA_GRAVADA", "VENTAS_NETAS_TARIFA_12"),
    "ventas_netas_tarifa_0": ("VENTAS_NETAS_TARIFA_0",),
    "ventas_netas_tarifa_variable": ("VENTAS_NETAS_TARIFA_VARIABLE",),
    "ventas_netas_tarifa_5": ("VENTAS_NETAS_TARIFA_5",),
    "exportaciones": ("EXPORTACIONES",),
    "total_ventas": ("TOTAL_VENTAS",),
    "compras_netas_tarifa_gravada": ("COMPRAS_NETAS_TARIFA_GRAVADA", "COMPRAS_NETAS_TARIFA_12"),
    "compras_netas_tarifa_0": ("COMPRAS_NETAS_TARIFA_0",),
    "importaciones": ("IMPORTACIONES",),
    "compras_rise": ("COMPRAS_RISE",),
    "total_compras": ("TOTAL_COMPRAS",),
}
CIIU_SECTIONS = set("ABCDEFGHIJKLMNOPQRSTU")
AMOUNT = re.compile(r"^-?(\d+(,\d*)?|,\d+)$")


class SchemaError(ValueError):
    """Archivo incompatible con la edición del diccionario."""


@dataclass
class Dictionary:
    editions: dict[str, dict] = field(default_factory=dict)

    def for_year(self, year: int) -> tuple[str, dict]:
        sheet = "Hasta 2024" if year <= 2024 else "Desde 2025"
        if sheet not in self.editions:
            raise SchemaError(f"El diccionario no tiene la hoja «{sheet}»")
        return sheet, self.editions[sheet]


def read_dictionary(path: Path) -> Dictionary:
    """Hojas del diccionario oficial con su identificador y sus variables (código y definición).

    Falla si un identificador no es el de una edición conocida: una edición nueva se revisa
    antes de leer datos con ella."""
    from python_calamine import CalamineWorkbook

    book = CalamineWorkbook.from_path(str(path))
    dictionary = Dictionary()
    for sheet in book.sheet_names:
        rows = [[str(c).strip() for c in r] for r in book.get_sheet_by_name(sheet).to_python()]
        identifier = next((r[1] for r in rows if r and r[0] == "Identificador"), None)
        header = next(i for i, r in enumerate(rows) if r and r[0] == "Código de la variable")
        variables = {r[0]: r[2] for r in rows[header + 1 :] if r and r[0]}
        if EDITIONS.get(sheet) != identifier:
            raise SchemaError(f"Edición desconocida del diccionario: {sheet!r} = {identifier!r}")
        dictionary.editions[sheet] = {"identificador": identifier, "variables": variables}
    return dictionary


def equivalent_columns(dictionary: Dictionary) -> dict[str, str]:
    """Columnas de ediciones distintas con la misma definición (base de la correspondencia)."""
    old = dictionary.editions["Hasta 2024"]["variables"]
    new = dictionary.editions["Desde 2025"]["variables"]
    return {o: n for o, d in old.items() for n, e in new.items() if o != n and d == e}


def sniff(raw: bytes) -> tuple[str, str]:
    """(codificación, separador) del archivo."""
    if raw.startswith(b"\xef\xbb\xbf"):
        encoding = "utf-8-sig"
    else:
        try:
            raw.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "latin-1"
    first = raw.split(b"\n", 1)[0].decode(encoding, errors="replace")
    delimiter = "|" if first.count("|") > first.count(",") else ","
    return encoding, delimiter


def parse_amount(text: str) -> int | None:
    """Importe con coma decimal a diezmilésimas exactas; vacío -> None (faltante, no cero).

    Acepta `,0000` (sin parte entera, ediciones antiguas); rechaza más de 4 decimales no nulos."""
    value = text.strip()
    if value == "":
        return None
    if not AMOUNT.match(value):
        raise ValueError(f"Importe inválido: {value!r}")
    whole, _, decimals = value.partition(",")
    if len(decimals) > 4 and decimals[4:].strip("0"):
        raise ValueError(f"Importe con más de 4 decimales: {value!r}")
    sign = -1 if whole.startswith("-") else 1
    return sign * (abs(int(whole or "0")) * SCALE + int((decimals + "0000")[:4]))


def to_decimal(scaled: int | None) -> Decimal | None:
    return None if scaled is None else Decimal(scaled) / SCALE


@dataclass
class YearData:
    year: int
    edition: str
    encoding: str
    delimiter: str
    columns: list[str]
    rows: list[dict]
    sha256: str


def read_year(path: Path, year: int, dictionary: Dictionary) -> YearData:
    """Lee y valida un CSV anual. Lanza SchemaError ante un esquema incompatible y ValueError
    ante filas inválidas, duplicadas o de otro año; no devuelve lecturas parciales."""
    raw = path.read_bytes()
    encoding, delimiter = sniff(raw)
    sheet, edition = dictionary.for_year(year)
    reader = csv.reader(io.StringIO(raw.decode(encoding)), delimiter=delimiter, quotechar='"')
    header = [c.strip() for c in next(reader)]
    expected = set(edition["variables"])
    if set(header) != expected or len(header) != len(expected):
        raise SchemaError(
            f"{path.name}: columnas incompatibles con «{sheet}» ({edition['identificador']}); "
            f"faltan {sorted(expected - set(header))}, sobran {sorted(set(header) - expected)}"
        )
    index = {name: i for i, name in enumerate(header)}
    measures = {
        name: next((index[c] for c in candidates if c in index), None)
        for name, candidates in MEASURES.items()
    }
    rows, seen, problems = [], set(), []
    for number, cells in enumerate(reader, start=2):
        if not cells:
            continue
        if len(cells) != len(header):
            problems.append(f"línea {number}: {len(cells)} campos en lugar de {len(header)}")
            continue
        key = tuple(cells[index[k]].strip() for k in KEYS)
        try:
            row_year, month = int(key[0]), int(key[1])
        except ValueError:
            problems.append(f"línea {number}: año o mes no numérico")
            continue
        if row_year != year or not 1 <= month <= 12:
            problems.append(f"línea {number}: año {row_year} o mes {month} fuera de rango")
            continue
        if key in seen:
            problems.append(f"línea {number}: clave duplicada {key}")
            continue
        seen.add(key)
        row = {
            "anio": row_year,
            "mes": month,
            "provincia": key[2],
            "canton": key[3],
            "sector": key[4],
        }
        try:
            for name, position in measures.items():
                if position is None:
                    row[name] = None
                    row[f"{name}_original"] = None
                else:
                    row[f"{name}_original"] = cells[position].strip()
                    row[name] = parse_amount(cells[position])
        except ValueError as error:
            problems.append(f"línea {number}: {error}")
            continue
        rows.append(row)
    if problems:
        raise ValueError(f"{path.name}: {len(problems)} filas inválidas; primeras: {problems[:5]}")
    return YearData(
        year=year,
        edition=edition["identificador"],
        encoding=encoding,
        delimiter=delimiter,
        columns=header,
        rows=rows,
        sha256=hashlib.sha256(raw).hexdigest(),
    )


def _sum(rows: list[dict], measure: str) -> int | None:
    """Suma de los valores presentes; None si la columna no se publica en ninguna fila."""
    values = [r[measure] for r in rows if r[measure] is not None]
    return sum(values) if values else None


def _missing(rows: list[dict], measure: str) -> int:
    """Celdas vacías de una columna publicada (no cuenta columnas inexistentes en la edición)."""
    return sum(1 for r in rows if r[measure] is None and r[f"{measure}_original"] is not None)


def identities(rows: list[dict], tolerance: int = 100) -> dict:
    """Filas que cumplen cada identidad contable posible del total de ventas (±0,01 USD)."""

    def holds(row, parts):
        if any(row[p] is None for p in (*parts, "total_ventas")):
            return None
        return abs(row["total_ventas"] - sum(row[p] for p in parts)) <= tolerance

    candidates = {
        "total = gravada + tarifa_0 + exportaciones": (
            "ventas_netas_tarifa_gravada", "ventas_netas_tarifa_0", "exportaciones"),
        "total = gravada + tarifa_0 + variable + tarifa_5 + exportaciones": (
            "ventas_netas_tarifa_gravada", "ventas_netas_tarifa_0",
            "ventas_netas_tarifa_variable", "ventas_netas_tarifa_5", "exportaciones"),
        "total = gravada + tarifa_0": ("ventas_netas_tarifa_gravada", "ventas_netas_tarifa_0"),
    }  # fmt: skip
    result = {}
    for label, parts in candidates.items():
        if any(all(r[p] is None for r in rows) for p in parts):
            result[label] = None  # la edición no publica alguna de las columnas
            continue
        checks = [holds(r, parts) for r in rows]
        complete = [r for r, c in zip(rows, checks, strict=True) if c is not None]
        residual = sum(r["total_ventas"] - sum(r[p] for p in parts) for r in complete)
        result[label] = {
            "filas_que_cumplen": sum(1 for c in checks if c),
            "filas_evaluables": len(complete),
            "filas_con_celdas_vacias": len(rows) - len(complete),
            "residuo_total_usd": str(to_decimal(residual)),
        }
    return result


def year_profile(data: YearData) -> dict:
    """Cobertura, categorías y totales de un año para el informe de calidad."""
    rows = data.rows
    months: dict[int, int] = {}
    sectors: dict[str, int] = {}
    for row in rows:
        months[row["mes"]] = months.get(row["mes"], 0) + 1
        sectors[row["sector"]] = sectors.get(row["sector"], 0) + 1
    empty = [r for r in rows if r["sector"] == ""]
    special = sorted(s for s in sectors if s and s not in CIIU_SECTIONS)
    nd = sorted({v for r in rows for v in (r["provincia"], r["canton"]) if v.upper() == "ND"})
    totals = {m: _sum(rows, m) for m in MEASURES}
    return {
        "anio": data.year,
        "edicion_diccionario": data.edition,
        "codificacion": data.encoding,
        "separador": data.delimiter,
        "columnas": len(data.columns),
        "sha256": data.sha256,
        "filas": len(rows),
        "meses": {str(m): months[m] for m in sorted(months)},
        "meses_ausentes": [m for m in range(1, 13) if m not in months],
        "sector_vacio": {
            "filas": len(empty),
            "total_ventas_usd": str(to_decimal(_sum(empty, "total_ventas") or 0)),
        },
        "codigos_no_ciiu": {s: sectors[s] for s in special},
        "valores_nd": nd,
        "totales_usd": {m: (None if v is None else str(to_decimal(v))) for m, v in totals.items()},
        "celdas_vacias": {m: n for m in MEASURES if (n := _missing(rows, m))},
        "provisional_total_menos_exportaciones_usd": str(
            to_decimal((totals["total_ventas"] or 0) - (totals["exportaciones"] or 0))
        ),
        "identidades": identities(rows),
        "definiciones_candidatas_usd": candidate_definitions(totals),
        "diagnostico_residuos": {
            "gravada_mas_cero": residual_diagnosis(
                rows, ("ventas_netas_tarifa_gravada", "ventas_netas_tarifa_0")
            ),
            "todas_las_tarifas": residual_diagnosis(rows, TARIFF_FIELDS)
            if data.year >= 2025 else None,
        },
    }  # fmt: skip


def candidate_definitions(totals: dict[str, int | None]) -> dict[str, str | None]:
    """Tres lecturas posibles de «ventas locales»; ninguna se elige por parecerse a un tablero."""

    def add(*names):
        values = [totals[n] for n in names]
        return None if any(v is None for v in values) else str(to_decimal(sum(values)))

    total, exports = totals["total_ventas"], totals["exportaciones"]
    return {
        "total_ventas_menos_exportaciones": None
        if total is None or exports is None else str(to_decimal(total - exports)),
        "gravada_mas_tarifa_0": add("ventas_netas_tarifa_gravada", "ventas_netas_tarifa_0"),
        "suma_ventas_netas": add(
            "ventas_netas_tarifa_gravada", "ventas_netas_tarifa_0",
            "ventas_netas_tarifa_variable", "ventas_netas_tarifa_5",
        ),
    }  # fmt: skip


# Medidas que se sirven al API y al portal (las demás quedan en Plata).
API_MEASURES = (
    "total_ventas", "exportaciones", "ventas_netas_tarifa_gravada", "ventas_netas_tarifa_0",
    "ventas_netas_tarifa_variable", "ventas_netas_tarifa_5", "total_compras", "importaciones",
)  # fmt: skip
NULL = -(2**63)  # celda vacía o columna no publicada


def compact_series(years: list[YearData]) -> tuple[dict, bytes, bytes]:
    """Índice y dos bloques binarios (int16 claves, int64 medidas) ordenados por clave.

    Formato de la librería estándar (`array`), sin dependencias en el API; las medidas son
    enteros exactos en diezmilésimas y `NULL` marca una celda vacía."""
    from array import array

    provinces = sorted({r["provincia"] for y in years for r in y.rows})
    cantons = sorted({(r["provincia"], r["canton"]) for y in years for r in y.rows})
    sectors = sorted({r["sector"] for y in years for r in y.rows})
    p_index = {p: i for i, p in enumerate(provinces)}
    c_index = {c: i for i, c in enumerate(cantons)}
    s_index = {s: i for i, s in enumerate(sectors)}
    rows = sorted(
        (r["anio"], r["mes"], p_index[r["provincia"]], c_index[(r["provincia"], r["canton"])],
         s_index[r["sector"]], tuple(NULL if r[m] is None else r[m] for m in API_MEASURES))
        for y in years for r in y.rows
    )  # fmt: skip
    keys, values = array("h"), array("q")
    for row in rows:
        keys.extend(row[:5])
        values.extend(row[5])
    if keys.itemsize != 2 or values.itemsize != 8:
        raise RuntimeError("Tamaños de array inesperados en esta plataforma")
    index = {
        "escala": SCALE,
        "nulo": NULL,
        "orden_bytes": "little",
        "claves": ["anio", "mes", "provincia", "canton", "sector"],
        "medidas": list(API_MEASURES),
        "filas": len(rows),
        "provincias": provinces,
        "cantones": [[p_index[p], c] for p, c in cantons],
        "sectores": sectors,
    }
    import sys

    if sys.byteorder != "little":
        keys.byteswap()
        values.byteswap()
    return index, keys.tobytes(), values.tobytes()


def fingerprint(index: dict, keys: bytes, values: bytes) -> str:
    digest = hashlib.sha256(json.dumps(index, sort_keys=True).encode())
    digest.update(keys)
    digest.update(values)
    return digest.hexdigest()


TARIFF_FIELDS = (
    "ventas_netas_tarifa_gravada", "ventas_netas_tarifa_0",
    "ventas_netas_tarifa_variable", "ventas_netas_tarifa_5",
)  # fmt: skip


def monthly_controls(rows: list[dict]) -> dict[tuple[int, int], dict]:
    """Controles por mes con la misma definición que el piloto de referencia (`mensual.csv`).

    Las tarifas no publicadas en una edición no suman; una celda vacía no se rellena (la fila
    cuenta como no evaluable en las diferencias)."""
    result: dict[tuple[int, int], dict] = {}
    for row in rows:
        month = result.setdefault((row["anio"], row["mes"]), {
            "filas": 0, "sin_sector": 0, "total_usd": 0, "exportaciones_usd": 0,
            "total_menos_exportaciones_usd": 0, "gravada_mas_cero_usd": 0,
            "suma_campos_tarifa_usd": 0, "difieren_par_mas_1_centavo": 0,
            "difieren_todas_mas_1_centavo": 0, "filas_no_evaluables": 0,
        })  # fmt: skip
        month["filas"] += 1
        month["sin_sector"] += row["sector"] == ""
        total, exports = row["total_ventas"], row["exportaciones"]
        pair = (row["ventas_netas_tarifa_gravada"], row["ventas_netas_tarifa_0"])
        tariffs = [row[f] for f in TARIFF_FIELDS if row[f] is not None]
        if total is None or exports is None or None in pair:
            month["filas_no_evaluables"] += 1
            continue
        net = total - exports
        month["total_usd"] += total
        month["exportaciones_usd"] += exports
        month["total_menos_exportaciones_usd"] += net
        month["gravada_mas_cero_usd"] += sum(pair)
        month["suma_campos_tarifa_usd"] += sum(tariffs)
        month["difieren_par_mas_1_centavo"] += abs(net - sum(pair)) > 100
        month["difieren_todas_mas_1_centavo"] += abs(net - sum(tariffs)) > 100
    return result


def _pct(part: int, whole: int) -> str | None:
    return f"{Decimal(part) / Decimal(whole) * 100:.4f}" if whole else None


def _stats(values: list[int]) -> dict:
    signed = sum(values)
    return {
        "suma_con_signo_usd": str(to_decimal(signed)),
        "suma_absoluta_usd": str(to_decimal(sum(abs(v) for v in values))),
        "filas_positivas": sum(1 for v in values if v > 100),
        "filas_negativas": sum(1 for v in values if v < -100),
        "filas_dentro_de_1_centavo": sum(1 for v in values if abs(v) <= 100),
        "magnitud_maxima_usd": str(to_decimal(max((abs(v) for v in values), default=0))),
    }


def residual_diagnosis(rows: list[dict], parts: tuple[str, ...], top: int = 8) -> dict | None:
    """Residuo por fila `total − exportaciones − Σ partes` desglosado por mes, sección,
    provincia y cantón. Describe dónde se concentra; no atribuye causas."""
    if any(all(r[p] is None for r in rows) for p in parts):
        return None
    usable = [r for r in rows if None not in (r["total_ventas"], r["exportaciones"],
                                              *(r[p] for p in parts))]  # fmt: skip
    residual = [
        (r, r["total_ventas"] - r["exportaciones"] - sum(r[p] for p in parts)) for r in usable
    ]
    total = sum(r["total_ventas"] for r in usable)
    net = sum(r["total_ventas"] - r["exportaciones"] for r in usable)
    signed = sum(v for _, v in residual)

    def by(key, limit=None):
        groups: dict = {}
        for row, value in residual:
            groups.setdefault(key(row), []).append(value)
        ordered = sorted(groups.items(), key=lambda kv: -abs(sum(kv[1])))
        return [
            {"clave": k, **_stats(v),
             "participacion_en_neto_anual": None if not signed else
             f"{Decimal(sum(v)) / Decimal(signed):.4f}"}
            for k, v in (ordered[:limit] if limit else ordered)
        ]  # fmt: skip

    exceptions = [(r, v) for r, v in residual if abs(v) > 100]
    listed = [
        {"mes": r["mes"], "provincia": r["provincia"], "canton": r["canton"],
         "sector": r["sector"], "residuo_usd": str(to_decimal(v))}
        for r, v in sorted(exceptions, key=lambda rv: -abs(rv[1]))[:25]
    ]  # fmt: skip
    return {
        "partes": list(parts),
        "filas_evaluables": len(usable),
        "filas_con_vacios": len(rows) - len(usable),
        **_stats([v for _, v in residual]),
        "porcentaje_sobre_total_ventas": _pct(signed, total),
        "porcentaje_sobre_total_menos_exportaciones": _pct(signed, net),
        "por_mes": by(lambda r: r["mes"]),
        "por_seccion": by(lambda r: r["sector"]),
        "por_provincia": by(lambda r: r["provincia"], top),
        "por_canton": by(lambda r: f"{r['provincia']} / {r['canton']}", top),
        "excepciones_mayor_a_1_centavo": len(exceptions),
        "excepciones_listadas": listed,
    }  # fmt: skip


def definition_totals(rows: list[dict], year: int, until_month: int, **filters) -> dict[str, int]:
    """Cuatro lecturas de ventas internas para enero..`until_month`, con filtros opcionales
    (`canton`, `sector`, `provincia`). `tarifas_12_15_y_0` sigue la definición publicada por la
    CCQ (gravadas 12 %/15 % y 0 %, sin exportaciones): en 2025 la tarifa variable y la de 5 %
    vienen dentro de la gravada y se restan; en 2026 se publican aparte; en 2024 no existen."""
    totals = dict.fromkeys(
        ("total_menos_exportaciones", "gravada_mas_cero", "tarifas_12_15_y_0", "todas_las_tarifas"),
        0,
    )
    for row in rows:
        if row["mes"] > until_month or any(row[k] != v for k, v in filters.items()):
            continue
        value = {k: row[k] or 0 for k in (*TARIFF_FIELDS, "total_ventas", "exportaciones")}
        pair = value["ventas_netas_tarifa_gravada"] + value["ventas_netas_tarifa_0"]
        special = value["ventas_netas_tarifa_variable"] + value["ventas_netas_tarifa_5"]
        totals["total_menos_exportaciones"] += value["total_ventas"] - value["exportaciones"]
        totals["gravada_mas_cero"] += pair
        totals["tarifas_12_15_y_0"] += pair - (special if year == 2025 else 0)
        totals["todas_las_tarifas"] += pair + special
    return totals
