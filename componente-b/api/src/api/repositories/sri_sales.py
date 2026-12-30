"""Ventas y compras del formulario 104 (SRI), publicadas por `etl historico ventas-sri`.

Agregados por mes, provincia, cantón y sector CIIU nivel 1: no describen empresas ni se reparten
entre ellas. Las sumas se hacen con enteros exactos (diezmilésimas de dólar) y se devuelven como
texto decimal. Un cantón siempre se filtra junto con su provincia (hay nombres repetidos)."""

from __future__ import annotations

import json
import sys
from array import array
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from api.config import sri_sales_dir

SECTIONS = {
    "A": "Agricultura, ganadería, silvicultura y pesca", "B": "Explotación de minas y canteras",
    "C": "Industrias manufactureras", "D": "Electricidad, gas y aire acondicionado",
    "E": "Agua, alcantarillado y gestión de desechos", "F": "Construcción",
    "G": "Comercio al por mayor y menor", "H": "Transporte y almacenamiento",
    "I": "Alojamiento y comidas", "J": "Información y comunicación",
    "K": "Actividades financieras y de seguros", "L": "Actividades inmobiliarias",
    "M": "Actividades profesionales, científicas y técnicas",
    "N": "Servicios administrativos y de apoyo", "O": "Administración pública y defensa",
    "P": "Enseñanza", "Q": "Salud humana y asistencia social",
    "R": "Artes, entretenimiento y recreación", "S": "Otras actividades de servicios",
    "T": "Hogares como empleadores", "U": "Organizaciones extraterritoriales",
}  # fmt: skip


def sector_label(code: str) -> str:
    if code == "":
        return "Sin sector informado"
    return SECTIONS.get(code, f"Código {code} del SRI (pendiente de documentar)")


class Series:
    def __init__(self, folder: Path) -> None:
        self.meta = json.loads((folder / "serie.json").read_text(encoding="utf-8"))
        self.keys, self.values = array("h"), array("q")
        self.keys.frombytes((folder / "serie_claves.bin").read_bytes())
        self.values.frombytes((folder / "serie_medidas.bin").read_bytes())
        if sys.byteorder != self.meta["orden_bytes"]:
            self.keys.byteswap()
            self.values.byteswap()
        self.width = len(self.meta["medidas"])
        self.null = self.meta["nulo"]
        self.provinces = {p: i for i, p in enumerate(self.meta["provincias"])}
        self.cantons = {(p, c): i for i, (p, c) in enumerate(self.meta["cantones"])}
        self.sectors = {s: i for i, s in enumerate(self.meta["sectores"])}
        self.by_province: dict[int, array] = {}
        self.by_canton: dict[int, array] = {}
        self.by_sector: dict[int, array] = {}
        self.months: dict[int, set[int]] = {}
        for row in range(self.meta["filas"]):
            year, month, province, canton, sector = self.keys[row * 5 : row * 5 + 5]
            self.months.setdefault(year, set()).add(month)
            self.by_province.setdefault(province, array("i")).append(row)
            self.by_canton.setdefault(canton, array("i")).append(row)
            self.by_sector.setdefault(sector, array("i")).append(row)

    def rows(self, province: int | None, canton: int | None, sector: int | None):
        if canton is not None:
            base = self.by_canton.get(canton, array("i"))
        elif province is not None:
            base = self.by_province.get(province, array("i"))
        elif sector is not None:
            base = self.by_sector.get(sector, array("i"))
        else:
            return range(self.meta["filas"])
        if sector is None or (canton is None and province is None):
            return base
        return [r for r in base if self.keys[r * 5 + 4] == sector]


@lru_cache(maxsize=2)
def _load(folder: str, stamp: int) -> Series:
    return Series(Path(folder))


def _series() -> Series | None:
    folder = sri_sales_dir()
    index = folder / "serie.json"
    if not index.is_file():
        return None
    return _load(str(folder), index.stat().st_mtime_ns)


def _money(value: int | None, scale: int) -> str | None:
    return None if value is None else f"{Decimal(value) / scale:f}"


class FilterError(ValueError):
    pass


def sales(
    year: int | None = None,
    province: str | None = None,
    canton: str | None = None,
    sector: str | None = None,
    breakdown: str | None = None,
) -> dict | None:
    data = _series()
    if data is None:
        return None
    return _sales(_series_stamp(), year, province, canton, sector, breakdown)


def _series_stamp() -> int:
    return (sri_sales_dir() / "serie.json").stat().st_mtime_ns


@lru_cache(maxsize=256)
def _sales(stamp, year, province, canton, sector, breakdown) -> dict:
    data = _series()
    meta, scale, width, null = data.meta, data.meta["escala"], data.width, data.null
    measures = meta["medidas"]
    if canton and not province:
        raise FilterError("El cantón requiere su provincia (hay nombres de cantón repetidos)")
    p_index = data.provinces.get(province) if province else None
    c_index = data.cantons.get((p_index, canton)) if canton else None
    s_index = data.sectors.get("" if sector == "SIN_SECTOR" else sector) if sector else None
    if (
        (province and p_index is None)
        or (canton and c_index is None)
        or (sector and s_index is None)
    ):
        raise FilterError("Provincia, cantón o sector inexistente en la serie")
    years = sorted(data.months)
    year = year or years[-1]
    if year not in data.months:
        raise FilterError(f"Año sin datos: {year}")
    monthly: dict[tuple[int, int], list[int]] = {}
    incomplete: dict[tuple[int, int], set[str]] = {}
    for row in data.rows(p_index, c_index, s_index):
        key = (data.keys[row * 5], data.keys[row * 5 + 1])
        sums = monthly.setdefault(key, [0] * width)
        base = row * width
        for i in range(width):
            value = data.values[base + i]
            if value == null:
                incomplete.setdefault(key, set()).add(measures[i])
            else:
                sums[i] += value
    series = [
        {"anio": y, "mes": m, **{measures[i]: _money(v, scale) for i, v in enumerate(sums)},
         "medidas_con_celdas_vacias": sorted(incomplete.get((y, m), ()))}
        for (y, m), sums in sorted(monthly.items())
    ]  # fmt: skip
    months = sorted(data.months[year])
    previous = year - 1
    missing_previous = [m for m in months if m not in data.months.get(previous, set())]

    def period_sum(y, month_list):
        totals, gaps = [0] * width, set()
        for m in month_list:
            sums = monthly.get((y, m))
            if sums:
                totals = [a + b for a, b in zip(totals, sums, strict=True)]
            gaps |= incomplete.get((y, m), set())
        return totals, gaps

    current, gaps_now = period_sum(year, months)
    before, gaps_before = period_sum(previous, months)
    accumulated = {}
    for i, name in enumerate(measures):
        reason = None
        if previous not in data.months:
            reason = "sin año anterior en la serie"
        elif missing_previous:
            reason = f"faltan meses en {previous}: {missing_previous}"
        elif name in gaps_now or name in gaps_before:
            reason = "celdas vacías en el periodo"
        elif before[i] <= 0:
            reason = "base cero o negativa: variación no calculable"
        accumulated[name] = {
            "actual": _money(current[i], scale),
            "anterior": None if previous not in data.months else _money(before[i], scale),
            "variacion": None if reason else f"{Decimal(current[i]) / Decimal(before[i]) - 1:.6f}",
            "motivo_no_calculable": reason,
            "incompleta": name in gaps_now,
        }
    result = {
        "fuente": meta["fuente"], "formulario": meta["formulario"], "url": meta["url"],
        "fichas_catalogo": meta["fichas_catalogo"], "licencia": meta["licencia"],
        "licencia_por_anio": meta["licencia_por_anio"],
        "redistribucion_csv": meta["redistribucion_csv"], "atribucion": meta["atribucion"],
        "unidad": meta["unidad"], "grano": meta["grano"], "periodo_serie": meta["periodo"],
        "version": {"huella": meta["huella"], "archivos": meta["archivos"],
                    "procesado": meta["procesado"]},
        "limites": meta["limites"],
        "nota_componentes": (
            "Tarifa variable y tarifa 5 % se publican desde 2025. En 2025 están incluidas en la "
            "tarifa gravada y en 2026 se publican aparte (identidades contables por fila en el "
            "informe de calidad): la tarifa gravada no es comparable entre esos años. El total "
            "declarado sí lo es."
        ),
        "filtro": {"provincia": province, "canton": canton, "sector": sector},
        "meses_disponibles": {str(y): sorted(m) for y, m in sorted(data.months.items())},
        "serie": series,
        "acumulado": {
            "anio": year, "meses": months, "anio_anterior": previous,
            "meses_faltantes_anio_anterior": missing_previous, "medidas": accumulated,
        },
    }  # fmt: skip
    if breakdown:
        result["desglose"] = _breakdown(data, year, months, previous, missing_previous,
                                        p_index, s_index, breakdown)  # fmt: skip
    return result


def _breakdown(data, year, months, previous, missing_previous, p_index, s_index, by):
    """Total declarado y exportaciones por provincia, cantón (de una provincia) o sector."""
    scale, width, null = data.meta["escala"], data.width, data.null
    measures = data.meta["medidas"]
    wanted = {months_ for months_ in months}
    position = {"provincia": 2, "canton": 3, "sector": 4}[by]
    if by == "canton" and p_index is None:
        raise FilterError("El desglose por cantón requiere una provincia")
    groups: dict[int, dict[int, list[int]]] = {}
    for row in data.rows(p_index, None, s_index if by != "sector" else None):
        y, m = data.keys[row * 5], data.keys[row * 5 + 1]
        if y not in (year, previous) or m not in wanted:
            continue
        sums = groups.setdefault(data.keys[row * 5 + position], {}).setdefault(y, [0] * width)
        for i in range(width):
            value = data.values[row * width + i]
            if value != null:
                sums[i] += value
    names = {
        "provincia": lambda k: data.meta["provincias"][k],
        "canton": lambda k: data.meta["cantones"][k][1],
        "sector": lambda k: (
            f"{data.meta['sectores'][k] or 'Sin sector'} · {sector_label(data.meta['sectores'][k])}"
        ),
    }[by]
    total_i = measures.index("total_ventas")
    rows = []
    for key, by_year in groups.items():
        now, before = by_year.get(year, [0] * width), by_year.get(previous)
        base = before[total_i] if before else 0
        rows.append({
            "clave": key, "nombre": names(key),
            **{m: _money(now[i], scale) for i, m in enumerate(measures)},
            "total_ventas_anio_anterior": _money(before[total_i], scale) if before else None,
            "variacion_total_ventas": None if missing_previous or base <= 0
            else f"{Decimal(now[total_i]) / Decimal(base) - 1:.6f}",
        })  # fmt: skip
    rows.sort(key=lambda r: -Decimal(r["total_ventas"]))
    return {"por": by, "anio": year, "meses": months, "filas": rows}
