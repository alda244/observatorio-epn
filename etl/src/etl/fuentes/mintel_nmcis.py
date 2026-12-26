"""Nivel de madurez de ciudades inteligentes y sostenibles (MINTEL), 2020 y 2022–2025.

Hechos comprobados el 26-12-2026 sobre los recursos del catálogo nacional (CC BY 4.0):
- La unidad es el gobierno autónomo descentralizado municipal (221 cantones por edición), no
  empresas, hogares ni personas. Cada GAD declara su situación; MINTEL no publica verificación.
- La encuesta sigue el modelo de madurez UIT-T Y.4904: preguntas sí/no codificadas por
  dimensión (E estrategia, I infraestructura TIC, D datos, S servicios y aplicaciones,
  V evaluación, según el texto de cada pregunta) y nivel (el dígito tras la letra, 1 a 5).
  2020 y 2022 tienen 39 preguntas; desde 2023 se desdoblan algunas y son 46.
- Los indicadores clave UIT-T Y.4903 acompañan a la encuesta. Solo «porcentaje de hogares con
  acceso a internet» (EC: ICT: ICT: 1C) está informado para los 221 cantones en todas las
  ediciones; el diccionario no documenta su fuente ni su método.
- Los archivos cambian de formato entre años (separador, coma o punto decimal, encabezados con
  la pregunta en lugar del código, filas vacías de relleno). Las columnas se asignan por
  posición con el diccionario de la misma edición, cuyo orden coincide con el del archivo.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import statistics
from collections import defaultdict
from pathlib import Path

from etl.fuentes.enemdu_tic import PROVINCES

DIMENSIONS = {
    "E": "Estrategia",
    "I": "Infraestructura TIC",
    "D": "Datos",
    "S": "Servicios y aplicaciones",
    "V": "Evaluación",
}
SURVEY = re.compile(r"^([EIDSV])(\d)(?:\.\d+)*$")
INTERNET = "EC: ICT: ICT: 1C"  # porcentaje de hogares con acceso a internet
MISSING = {"", "N/D", "N / D", "#N/A", "ND", "N/A"}


def _text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _table(path: Path) -> list[list[str]]:
    if path.suffix == ".ods":
        from python_calamine import CalamineWorkbook

        book = CalamineWorkbook.from_path(str(path))
        sheet = book.get_sheet_by_name(book.sheet_names[0]).to_python()
        return [[_cell(c) for c in row] for row in sheet]
    text = _text(path)
    sample = "\n".join(text.splitlines()[:8])
    delimiter = max((";", ",", "\t"), key=sample.count)
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


def _cell(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def dictionary(path: Path) -> list[tuple[str, str]]:
    """Pares (código, descripción) del diccionario de datos, en el orden del archivo."""
    rows = _table(path)
    start = next(i for i, r in enumerate(rows) if r and r[0].strip() == "Nombre del campo")
    return [(r[0].strip(), r[1].strip()) for r in rows[start + 1 :] if r and r[0].strip()]


def _percentage(value: str) -> float | None:
    value = value.strip().replace(" ", "")
    if not value.endswith("%"):
        return None
    try:
        number = float(value[:-1].replace(",", "."))
    except ValueError:
        return None
    return round(number / 100, 6) if 0 <= number <= 100 else None


def read_edition(data: Path, fields: list[tuple[str, str]]) -> dict:
    """GAD de una edición con sus respuestas sí/no y el porcentaje de hogares con internet."""
    rows = _table(data)
    codes = [code for code, _ in fields]
    texts = dict(fields)
    survey = [(i, c) for i, c in enumerate(codes) if SURVEY.match(c)]
    internet = codes.index(INTERNET) if INTERNET in codes else None
    records, discarded = [], 0
    for row in rows[1:]:
        if not row or not row[0].strip()[:4].isdigit():
            discarded += 1  # filas vacías de relleno y encabezados repetidos
            continue
        canton = row[4].strip().zfill(4)
        # 2024–2025 publican «Cantón» y «Provincia - CANTÓN» donde el diccionario dice
        # «Código Provincia» y «CANTÓN»: entonces el nombre está en la tercera columna.
        name = row[3].strip()
        if not row[2].strip().isdigit() and row[2].strip():
            name = row[2].strip()
        answers, invalid = {}, 0
        for index, code in survey:
            value = row[index].strip().upper() if index < len(row) else ""
            if value in ("SI", "SÍ"):
                answers[code] = True
            elif value == "NO":
                answers[code] = False
            elif value not in MISSING:
                invalid += 1  # valores numéricos o porcentajes en una pregunta sí/no
        value = row[internet] if internet is not None and internet < len(row) else ""
        records.append({
            "anio": int(row[0].strip()[:4]),
            "codigo_canton": canton,
            "provincia": PROVINCES.get(int(canton[:2]), "Zona no delimitada"),
            "canton": name.title(),
            "respuestas": answers,
            "no_validas": invalid,
            "internet_hogares": _percentage(value),
        })  # fmt: skip
    return {
        "archivo": data.name,
        "sha256": hashlib.sha256(data.read_bytes()).hexdigest(),
        "preguntas": [(c, texts[c]) for _, c in survey],
        "filas_descartadas": discarded,
        "gad": records,
    }


def _share(yes: int, no: int) -> float | None:
    return round(yes / (yes + no), 4) if yes + no else None


def _quantiles(values: list[float]) -> dict:
    if not values:
        return {"informados": 0}
    ordered = sorted(values)
    deciles = statistics.quantiles(ordered, n=10) if len(ordered) > 1 else [ordered[0]] * 9
    return {
        "informados": len(ordered),
        "mediana": round(statistics.median(ordered), 4),
        "p10": round(deciles[0], 4),
        "p90": round(deciles[-1], 4),
        "minimo": round(ordered[0], 4),
        "maximo": round(ordered[-1], 4),
    }


def summarize(edition: dict) -> dict:
    """Agregados descriptivos de una edición: por pregunta, nivel, dimensión y provincia."""
    records = edition["gad"]
    questions = []
    by_level: dict = defaultdict(lambda: [0, 0])
    by_dimension: dict = defaultdict(lambda: [0, 0])
    for code, text in edition["preguntas"]:
        yes = sum(1 for r in records if r["respuestas"].get(code) is True)
        no = sum(1 for r in records if r["respuestas"].get(code) is False)
        letter, level = SURVEY.match(code).groups()
        by_level[level][0] += yes
        by_level[level][1] += no
        by_dimension[letter][0] += yes
        by_dimension[letter][1] += no
        questions.append({
            "codigo": code, "nivel": int(level), "dimension": DIMENSIONS[letter],
            "pregunta": re.sub(r"\s*\((texto|numérico)\)$", "", text),
            "gad_si": yes, "gad_no": no, "gad_sin_respuesta": len(records) - yes - no,
            "proporcion_si": _share(yes, no),
        })  # fmt: skip
    provinces: dict = defaultdict(lambda: {"gad": 0, "gad_con_respuesta": 0, "si": 0, "no": 0})
    internet: dict = defaultdict(list)
    for record in records:
        group = provinces[record["provincia"]]
        group["gad"] += 1
        group["gad_con_respuesta"] += bool(record["respuestas"])
        group["si"] += sum(record["respuestas"].values())
        group["no"] += sum(1 for v in record["respuestas"].values() if not v)
        if record["internet_hogares"] is not None:
            internet[record["provincia"]].append(record["internet_hogares"])
    valid = sum(len(r["respuestas"]) for r in records)
    return {
        "archivo": edition["archivo"],
        "sha256": edition["sha256"],
        "gad_publicados": len(records),
        "gad_con_respuesta": sum(1 for r in records if r["respuestas"]),
        "preguntas": len(questions),
        "respuestas_validas": valid,
        "tasa_respuesta": round(valid / (len(records) * len(questions)), 4) if records else None,
        "valores_no_validos": sum(r["no_validas"] for r in records),
        "filas_descartadas": edition["filas_descartadas"],
        "por_pregunta": questions,
        "por_nivel": {
            int(k): {"si": v[0], "no": v[1], "proporcion_si": _share(*v)}
            for k, v in sorted(by_level.items())
        },
        "por_dimension": {
            DIMENSIONS[k]: {"si": v[0], "no": v[1], "proporcion_si": _share(*v)}
            for k, v in sorted(by_dimension.items())
        },
        "por_provincia": {
            name: {**v, "proporcion_si": _share(v["si"], v["no"])}
            for name, v in sorted(provinces.items())
        },
        "internet_hogares": {
            **_quantiles([r["internet_hogares"] for r in records if r["internet_hogares"]]),
            "mediana_por_provincia": {
                name: round(statistics.median(values), 4)
                for name, values in sorted(internet.items())
            },
        },
    }


def internet_breaks(editions: dict[int, dict], threshold: float = 0.30) -> list[dict]:
    """Cantones cuyo porcentaje de hogares con internet cambia más que `threshold` entre
    ediciones consecutivas: señal de cambio de fuente o de método, no de tendencia."""
    years = sorted(editions)
    series = {
        year: {r["codigo_canton"]: r["internet_hogares"] for r in editions[year]["gad"]}
        for year in years
    }
    result = []
    for before, after in zip(years, years[1:], strict=False):
        jumps = [
            abs(series[after][c] - series[before][c])
            for c in series[after]
            if series[after][c] is not None and series[before].get(c) is not None
        ]
        result.append({
            "desde": before, "hasta": after, "cantones_comparados": len(jumps),
            "cambios_mayores_al_umbral": sum(1 for j in jumps if j > threshold),
            "mediana_cambio_absoluto": round(statistics.median(jumps), 4) if jumps else None,
        })  # fmt: skip
    return result
