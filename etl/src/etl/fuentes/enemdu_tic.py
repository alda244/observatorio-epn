"""Indicadores TIC de hogares y personas (ENEMDU, módulo TIC, INEC), 2022–2025.

Reproduce la sintaxis oficial «Indicadores de TICs y uso de internet» (idéntica en 2022–2025):
x1 equipamiento tecnológico del hogar (computadora de escritorio o portátil), x2 hogares con
acceso a internet, x3 personas de 5 años o más que han usado internet, x4 con celular activado,
x5 con teléfono inteligente y x6 analfabetismo digital (personas de 15 a 49 años sin celular
activado, sin computadora ni tableta en los últimos 12 meses y sin uso de internet).

Estimador de razón ponderado con `fexp`; error estándar por linealización de Taylor con estratos
(`estrato`) y conglomerados (`upm`), estimador con reemplazo, como el plan muestral del INEC. Los
indicadores de hogar se calculan sobre el jefe de hogar (`p04 = 1`) unido a vivienda por
`id_hogar`. Describe hogares y personas; nunca empresas.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
import zipfile
from collections import defaultdict
from pathlib import Path

PROVINCES = {
    1: "Azuay", 2: "Bolívar", 3: "Cañar", 4: "Carchi", 5: "Cotopaxi", 6: "Chimborazo",
    7: "El Oro", 8: "Esmeraldas", 9: "Guayas", 10: "Imbabura", 11: "Loja", 12: "Los Ríos",
    13: "Manabí", 14: "Morona Santiago", 15: "Napo", 16: "Pastaza", 17: "Pichincha",
    18: "Tungurahua", 19: "Zamora Chinchipe", 20: "Galápagos", 21: "Sucumbíos",
    22: "Orellana", 23: "Santo Domingo de los Tsáchilas", 24: "Santa Elena",
}  # fmt: skip
INDICATORS = {
    "equipamiento_hogar": ("Hogares con equipamiento tecnológico (computadora)", "hogares"),
    "hogares_internet": ("Hogares con acceso a internet", "hogares"),
    "personas_internet": ("Personas que han usado internet (5 años o más)", "personas"),
    "celular_activado": ("Personas con teléfono celular activado (5 años o más)", "personas"),
    "telefono_inteligente": ("Personas con teléfono inteligente (5 años o más)", "personas"),
    "analfabetismo_digital": ("Personas con analfabetismo digital (15 a 49 años)", "personas"),
}
CV_LIMIT = 0.15  # coeficiente de variación a partir del cual la estimación es poco precisa


def _rows(archive: zipfile.ZipFile, kind: str) -> list[dict]:
    name = next(n for n in archive.namelist() if kind in n and n.endswith(".csv"))
    raw = archive.read(name)
    text = raw.decode("utf-8-sig") if raw.startswith(b"\xef\xbb\xbf") else raw.decode("latin-1")
    first = text.split("\n", 1)[0]
    delimiter = max((";", ",", "\t"), key=first.count)
    return list(csv.DictReader(io.StringIO(text), delimiter=delimiter))


def _num(value: str) -> float | None:
    value = (value or "").strip().replace(",", ".")
    return float(value) if value else None


def _code(value: str) -> int | None:
    number = _num(value)
    return None if number is None else int(number)


def _home_key(row: dict, composite: bool) -> str | tuple:
    if not composite:
        return row["id_hogar"]
    return tuple(_code(row[k]) for k in ("ciudad", "conglomerado", "panelm", "vivienda", "hogar"))


def join_method(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        housing = _rows(archive, "vivienda")
    if any("E+" in r["id_hogar"].upper() for r in housing[:50]):
        return "clave compuesta (id_hogar de vivienda publicado en notación científica)"
    return "id_hogar"


def units(path: Path) -> list[dict]:
    """Unidades de análisis con sus pares (numerador, denominador) por indicador."""
    with zipfile.ZipFile(path) as archive:
        people = _rows(archive, "persona")
        housing = _rows(archive, "vivienda")
    # 2023 publica id_hogar de vivienda en notación científica (precisión perdida): se une por
    # la clave compuesta que ambos archivos comparten.
    composite = any("E+" in r["id_hogar"].upper() for r in housing[:50])
    homes = {_home_key(r, composite): r for r in housing}
    result = []
    for person in people:
        age, head = _code(person["p03"]), _code(person["p04"])
        city = _code(person["ciudad"])
        unit = {
            "peso": _num(person["fexp"]) or 0.0,
            "estrato": person["estrato"].strip(),
            "upm": person["upm"].strip(),
            "area": "Urbana" if _code(person["area"]) == 1 else "Rural",
            "sexo": {1: "Hombre", 2: "Mujer"}.get(_code(person["p02"]), "No informa"),
            "provincia": PROVINCES.get(city // 10000 if city else -1, "Zona no delimitada"),
            "pares": {},
        }
        code = {k: _code(person.get(k, "")) for k in
                ("pt2a", "pt01a", "pt1a", "pt3c01", "pt3c02", "pt3c03")}  # fmt: skip
        if head == 1:
            home = homes.get(_home_key(person, composite), {})
            equipment = (
                _code(home.get("eqt19a012", "")) == 1 or _code(home.get("eqt19a011", "")) == 1
            )
            unit["pares"]["equipamiento_hogar"] = (int(equipment), 1)
            unit["pares"]["hogares_internet"] = (int(_code(home.get("vi20", "")) == 1), 1)
        if age is not None and 5 <= age <= 98:
            unit["pares"]["personas_internet"] = (int(code["pt2a"] == 1), 1)
            unit["pares"]["celular_activado"] = (int(code["pt01a"] == 1), 1)
            unit["pares"]["telefono_inteligente"] = (
                int(code["pt1a"] == 1 and code["pt01a"] == 1),
                1,
            )
        if age is not None and 15 <= age <= 49:
            illiterate = all(code[k] == 2 for k in ("pt01a", "pt3c01", "pt3c02", "pt3c03", "pt2a"))
            unit["pares"]["analfabetismo_digital"] = (int(illiterate), 1)
        result.append(unit)
    return result


# Especialistas TIC por ocupación CIUO-08 (p41, cuatro dígitos), según la definición de
# Eurostat y la OCDE de «ICT specialists in employment». Núcleo: gerentes de servicios TIC (133),
# desarrolladores y analistas (251), profesionales de bases de datos y redes (252) y técnicos de
# operaciones TIC y de telecomunicaciones (351, 352). Amplia: añade ingenieros electrónicos y de
# telecomunicaciones (2152, 2153), diseñadores multimedia (2166), formadores en TI (2356),
# profesionales de ventas TIC (2434), técnicos en electrónica (3114) e instaladores (742).
ICT_CORE = ("133", "251", "252", "351", "352")
ICT_BROAD = ICT_CORE + ("2152", "2153", "2166", "2356", "2434", "3114", "742")
ICT_INDICATORS = {
    "especialistas_tic": "Especialistas TIC (núcleo) entre las personas ocupadas",
    "especialistas_tic_amplio": "Especialistas TIC (definición amplia) entre las personas ocupadas",
    "mujeres_especialistas_tic": "Mujeres entre los especialistas TIC (núcleo)",
}


def ict_units(path: Path) -> list[dict]:
    """Personas ocupadas (empleo = 1) con los pares de los indicadores de especialistas TIC."""
    with zipfile.ZipFile(path) as archive:
        people = _rows(archive, "persona")
    result = []
    for person in people:
        if _code(person.get("empleo", "")) != 1:
            continue
        occupation = (person.get("p41") or "").strip().split(".")[0]
        core = occupation.startswith(ICT_CORE)
        woman = _code(person["p02"]) == 2
        city = _code(person["ciudad"])
        pairs = {
            "especialistas_tic": (int(core), 1),
            "especialistas_tic_amplio": (int(occupation.startswith(ICT_BROAD)), 1),
        }
        if core:
            pairs["mujeres_especialistas_tic"] = (int(woman), 1)
        result.append({
            "peso": _num(person["fexp"]) or 0.0,
            "estrato": person["estrato"].strip(),
            "upm": person["upm"].strip(),
            "area": "Urbana" if _code(person["area"]) == 1 else "Rural",
            "sexo": "Mujer" if woman else "Hombre",
            "provincia": PROVINCES.get(city // 10000 if city else -1, "Zona no delimitada"),
            "pares": pairs,
            "con_ocupacion": bool(occupation),
        })  # fmt: skip
    return result


def estimate_ict(path: Path) -> dict:
    rows = ict_units(path)
    result = {}
    for indicator in ICT_INDICATORS:
        by_domain = {}
        for name in ("nacional", "area", "sexo"):
            key = DOMAINS[name]
            categories = sorted({key(u) for u in rows if indicator in u["pares"]})
            by_domain[name] = {
                c: ratio(rows, indicator, lambda u, c=c, key=key: key(u) == c) for c in categories
            }
        result[indicator] = by_domain
    return {
        "ocupados_en_muestra": len(rows),
        "ocupados_sin_codigo_de_ocupacion": sum(1 for u in rows if not u["con_ocupacion"]),
        "especialistas_en_muestra": sum(u["pares"]["especialistas_tic"][0] for u in rows),
        "indicadores": result,
    }


def ratio(rows: list[dict], indicator: str, domain=lambda u: True) -> dict | None:
    """Razón ponderada con error estándar por linealización (estratos y UPM, con reemplazo)."""
    sample = [(u, *u["pares"][indicator]) for u in rows if indicator in u["pares"] and domain(u)]
    if not sample:
        return None
    numerator = sum(u["peso"] * x for u, x, _ in sample)
    denominator = sum(u["peso"] * y for u, _, y in sample)
    estimate = numerator / denominator
    psu: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for u, x, y in sample:
        psu[u["estrato"]][u["upm"]] += u["peso"] * (x - estimate * y) / denominator
    variance = 0.0
    for clusters in psu.values():
        n = len(clusters)
        if n < 2:
            continue  # estrato con una sola UPM en el dominio: no aporta varianza estimable
        mean = sum(clusters.values()) / n
        variance += n / (n - 1) * sum((z - mean) ** 2 for z in clusters.values())
    se = math.sqrt(variance)
    return {
        "valor": round(estimate, 6),
        "error_estandar": round(se, 6),
        "cv": round(se / estimate, 4) if estimate else None,
        "ic95": [
            round(max(0.0, estimate - 1.96 * se), 6),
            round(min(1.0, estimate + 1.96 * se), 6),
        ],
        "n_muestra": len(sample),
        "numerador_expandido": round(numerator),
        "denominador_expandido": round(denominator),
        "precision": "baja" if estimate and se / estimate > CV_LIMIT else "adecuada",
    }


DOMAINS = {
    "nacional": lambda u: "Total",
    "area": lambda u: u["area"],
    "sexo": lambda u: u["sexo"],
    "provincia": lambda u: u["provincia"],
}


def estimate_year(path: Path) -> dict:
    rows = units(path)
    result = {}
    for indicator in INDICATORS:
        by_domain = {}
        for name, key in DOMAINS.items():
            categories = sorted({key(u) for u in rows if indicator in u["pares"]})
            by_domain[name] = {
                c: ratio(rows, indicator, lambda u, c=c, key=key: key(u) == c) for c in categories
            }
        result[indicator] = by_domain
    return {
        "archivo": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "personas_en_muestra": len(rows),
        "hogares_en_muestra": sum(1 for u in rows if "hogares_internet" in u["pares"]),
        "indicadores": result,
    }


def official_percentages(workbook: Path) -> dict:
    """Porcentajes publicados (hoja «2. Porcentaje») por periodo, indicador y columna."""
    from python_calamine import CalamineWorkbook

    rows = CalamineWorkbook.from_path(str(workbook)).get_sheet_by_name("2. Porcentaje").to_python()
    columns = ["Total", "Urbana", "Rural", "Hombre", "Mujer"]
    order = list(INDICATORS)
    result: dict = {}
    for row in rows:
        if str(row[0]).strip() != "ENEMDU":
            continue
        period = str(row[1]).strip()
        year = 2000 + int(period[-2:]) if period[-2:].isdigit() else None
        if year is None:
            continue
        values = result.setdefault(year, {})
        indicator = order[len(values)] if len(values) < len(order) else None
        if indicator:
            values[indicator] = {c: float(row[3 + i]) / 100 for i, c in enumerate(columns)}
    return result


def official_history(workbook: Path) -> list[dict]:
    """Serie histórica publicada (hoja «3. Series»): nacional, urbana y rural por año."""
    from python_calamine import CalamineWorkbook

    rows = CalamineWorkbook.from_path(str(workbook)).get_sheet_by_name("3. Series").to_python()
    labels = {
        "equipamiento": "equipamiento_hogar", "hogares con acceso": "hogares_internet",
        "utilizan internet": "personas_internet", "celular activado": "celular_activado",
        "inteligente": "telefono_inteligente", "analfabetismo": "analfabetismo_digital",
    }  # fmt: skip
    series = []
    for row in rows:
        if str(row[0]).strip() != "ENEMDU":
            continue
        name = str(row[1]).lower()
        indicator = next((v for k, v in labels.items() if k in name), None)
        if indicator is None or not str(row[2]).strip():
            continue
        series.append({
            "indicador": indicator, "anio": int(float(row[2])),
            **{c: float(row[3 + i]) / 100 for i, c in enumerate(("Total", "Urbana", "Rural"))
               if str(row[3 + i]).strip()},
        })  # fmt: skip
    return series


def official_population(workbook: Path) -> dict:
    """Totales expandidos publicados (hoja «1. Población») por año, indicador y columna."""
    from python_calamine import CalamineWorkbook

    rows = CalamineWorkbook.from_path(str(workbook)).get_sheet_by_name("1. Población").to_python()
    columns = ["Total", "Urbana", "Rural", "Hombre", "Mujer"]
    order, result = list(INDICATORS), {}
    for row in rows:
        period = str(row[1]).strip()
        if str(row[0]).strip() != "ENEMDU" or not period[-2:].isdigit():
            continue
        values = result.setdefault(2000 + int(period[-2:]), {})
        if len(values) < len(order):
            values[order[len(values)]] = {c: float(row[3 + i]) for i, c in enumerate(columns)}
    return result
