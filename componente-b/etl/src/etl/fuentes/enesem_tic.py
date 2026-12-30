"""Módulo TIC de la Encuesta Estructural Empresarial (ENESEM) 2024 del INEC.

Publica los cuadros oficiales tabulados (por sector económico y por tamaño de empresa) en
formato largo y valida la lectura reproduciendo el cuadro 1-A desde los microdatos con su
factor de expansión. Son estadísticas agregadas: no se asignan a empresas individuales."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from etl import config

EDITION = 2024
SOURCE_URL = (
    "https://www.ecuadorencifras.gob.ec/documentos/web-inec/Estadisticas_Economicas/"
    "Encuesta_Estructural_Empresarial/2024/2024_ENESEM_Modulo_de_TIC.zip"
)
LICENSE = "CC-BY-4.0"
TABLES_DIR = "2024_ENESEM_TIC_Tabulados_csv/"
MICRODATA = "2024_ENESEM_BDD_CSV_TIC/INEC_Encuesta Estructural Empresarial_TIC_2024.csv"


def _number(text: str, style: str = "es") -> float | None:
    """Número de un cuadro: estilo «es» (1.234,5) o «us» (1,234.5); «44.1%» es 0,441."""
    text = (text or "").strip()
    if not text or text in {"-", "—"}:
        return None
    percent = text.endswith("%")
    text = text.rstrip("%").strip()
    if style == "us":
        # Algunos cuadros «us» escriben el porcentaje con coma decimal («39,1%»): una coma
        # seguida de uno o dos dígitos es decimal; con tres, separador de miles.
        if re.fullmatch(r"-?\d+,\d{1,2}", text):
            text = text.replace(",", ".")
        text = text.replace(",", "")
    else:
        text = text.replace(".", "").replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    return value / 100 if percent else value


def _rows(raw: bytes) -> tuple[list[list[str]], str]:
    """Filas y estilo numérico de un cuadro: UTF-8 o Latin-1, separado por «;» o «,»."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    sample = text[:3000]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    style = "es" if delimiter == ";" else "us"
    return list(csv.reader(io.StringIO(text), delimiter=delimiter)), style


def parse_table(raw: bytes, table: str, title: str) -> list[dict]:
    """Un cuadro oficial en formato largo: una fila por categoría e indicador.

    Los encabezados tienen dos niveles: el grupo (se arrastra hacia la derecha) y el detalle
    («Total», una opción o «%»). Un «%» toma el nombre de la columna anterior."""
    rows, style = _rows(raw)
    # Algunas ediciones empiezan los cuadros en la primera columna; se alinean a la segunda.
    if any(r and r[0].strip().startswith("Código") for r in rows):
        rows = [["", *r] for r in rows]
    header = next(i for i, r in enumerate(rows) if len(r) > 1 and r[1].startswith("Código"))
    # Los encabezados tienen dos o tres niveles; el último contiene «%» en las columnas de
    # proporción. Cada nivel se arrastra hacia la derecha y la etiqueta es la más específica.
    last = next(
        (i for i in range(header + 1, header + 4) if "%" in [c.strip() for c in rows[i]]),
        header + 1,
    )
    levels = rows[header : last + 1]
    dimension = "tamano" if "tama" in rows[header][2].lower() else "sector"
    labels: dict[int, tuple[str, str]] = {}
    carried = [""] * len(levels)
    previous = ""
    width = max(len(r) for r in levels)
    for column in range(3, width):
        cells = [r[column].strip() if column < len(r) else "" for r in levels]
        for depth, cell in enumerate(cells[:-1]):
            if cell:
                carried[depth] = cell
                carried[depth + 1 :] = [""] * (len(carried) - depth - 1)
        if cells[-1] == "%":
            if previous:
                labels[column] = (previous + " (%)", "proporcion")
            continue
        specific = [
            c for c in [*carried[:-1], cells[-1]] if c and not c.lower().startswith("total")
        ]
        label = specific[-1] if specific else carried[0]
        if not label:
            continue
        low = label.lower()
        unit = "usd" if ("valor" in low or "gasto" in low or "monto" in low) else "numero"
        labels[column] = (label, unit)
        previous = label
    records = []
    for row in rows[last + 1 :]:
        if len(row) < 3 or not (row[1].strip() or row[2].strip()):
            if records:
                break
            continue
        category = row[2].strip()
        for column, (label, unit) in labels.items():
            value = _number(row[column], style) if column < len(row) else None
            if value is not None:
                records.append(
                    {
                        "cuadro": table,
                        "titulo": title,
                        "dimension": dimension,
                        "codigo": row[1].strip() or None,
                        "categoria": category,
                        "indicador": label,
                        "unidad": unit,
                        "valor": value,
                    }
                )
    return records


def reproduce_investment(raw: bytes) -> dict[str, dict[str, float]]:
    """Cuadro 1-A desde los microdatos: empresas y empresas con inversión en TIC por sector."""
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig", errors="replace")), delimiter=";")
    totals: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"empresas": Decimal(0), "con_inversion": Decimal(0)}
    )
    seen = set()
    for row in rows:
        company, weight = row["id_empresa"], Decimal(row["f_exp"].replace(",", "."))
        if not company or company in seen or weight <= 0:
            raise ValueError("Identidad o factor de expansión inválido")
        seen.add(company)
        for group in ("Total Nacional", row["cod_sector"]):
            totals[group]["empresas"] += weight
            if row["tic1_1"].strip() == "1":
                totals[group]["con_inversion"] += weight
    return {k: {n: float(v) for n, v in values.items()} for k, values in totals.items()}


def process_tic(zip_path: Path | None = None, destino: Path | None = None) -> dict:
    zip_path = zip_path or (
        config.DATOS / "crudo/inec/enesem/tic_2024/2024_ENESEM_Modulo_de_TIC.zip"
    )
    destino = destino or config.DATOS / "plata/historico/inec/enesem_tic"
    body = zip_path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        index, _ = _rows(archive.read(TABLES_DIR + "Índice.csv"))
        titles = {
            r[1].replace("Cuadro No.", "").strip(): r[2].strip()
            for r in index
            if len(r) > 2 and r[1].startswith("Cuadro")
        }
        records = []
        for table, title in sorted(titles.items()):
            records += parse_table(archive.read(f"{TABLES_DIR}C{table}.csv"), table, title)
        reproduced = reproduce_investment(archive.read(MICRODATA))
    published = {
        (r["codigo"] or "Total Nacional"): r["valor"]
        for r in records
        if r["cuadro"] == "1A" and r["indicador"] == "Con inversión en TIC"
    }
    differences = {
        group: abs(reproduced[group]["con_inversion"] - value) / value
        for group, value in published.items()
        if group in reproduced and value
    }
    if not differences or max(differences.values()) > 0.001:
        raise ValueError(f"El cuadro 1-A no se reproduce desde los microdatos: {differences}")
    result = {
        "edicion": EDITION,
        "fuente": "INEC, Encuesta Estructural Empresarial (ENESEM), módulo TIC",
        "url": SOURCE_URL,
        "licencia": LICENSE,
        "sha256": hashlib.sha256(body).hexdigest(),
        "granularidad": "agregado por sector económico o tamaño de empresa; no por empresa",
        "validacion": {
            "cuadro": "1A",
            "diferencia_relativa_maxima": max(differences.values()),
            "grupos": len(differences),
        },
        "cuadros": {k: v for k, v in sorted(titles.items())},
        "registros": records,
    }
    destino.mkdir(parents=True, exist_ok=True)
    target = destino / f"{EDITION}.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(target)
    return {k: v for k, v in result.items() if k != "registros"} | {
        "registros": len(records),
        "destino": str(target),
    }


# Serie armonizada 2016–2024. Los códigos de pregunta cambian de significado entre el
# cuestionario de 2016–2021 («antiguo») y el de 2022–2024 («nuevo»), por lo que la serie se
# arma por concepto y nunca por código. Solo entran conceptos con la misma pregunta en ambos.
HARMONIZED = {
    "inversion_tic": ("tic1_1", "tic1_1", "Invirtieron en TIC"),
    "acceso_internet": ("tic2_1", "tic2_1", "Disponían de acceso a internet"),
    "banda_ancha_fija": ("tic2_2", "tic2_2a", "Conexión por banda ancha fija"),
    "banda_ancha_movil": ("tic2_3", "tic2_2b", "Conexión por banda ancha móvil"),
    "servicios_nube": ("tic2_6c", "tic2_4c", "Usaron servicios en la nube"),
    "banca_internet": ("tic2_6f", "tic2_4f", "Hicieron transacciones bancarias por internet"),
    "gobierno_internet": (
        "tic2_6e",
        "tic2_4e",
        "Interactuaron con entidades públicas por internet",
    ),
    "pagina_web": ("tic2_8", "tic2_6", "Tenían sitio o página web"),
    "intranet": ("tic2_9", "tic2_7a", "Tenían intranet"),
    "red_local": ("tic2_11", "tic2_8", "Tenían red de área local (LAN)"),
    "venta_internet": ("tic3_1", "tic3_1", "Vendieron por internet"),
    "compra_internet": ("tic3_2", "tic3_2", "Compraron por internet"),
    "firma_digital": ("tic4_3", "tic4_3", "Usaron firma digital"),
}
SERIES_FILES = {
    "tic_2016_2018/2016_2017_2018_MODULO_TIC.zip": "https://www.ecuadorencifras.gob.ec/documentos/"
    "web-inec/Estadisticas_Economicas/Encuesta_Estructural_Empresarial/2018/"
    "2016_2017_2018_MODULO_TIC.zip",
    "tic_2019/2019_ENESEM_Modulo_TIC.zip": None,
    "tic_2020/2020_ENESEM_Modulo_de_TIC.zip": None,
    "tic_2021/2021_ENESEM_Modulo_de_TIC.zip": None,
    "tic_2022/2022_ENESEM_Modulo_de_TIC.zip": None,
    "tic_2023/2023_ENESEM_Modulo_de_TIC.zip": None,
    "tic_2024/2024_ENESEM_Modulo_de_TIC.zip": None,
}


def _members(archive: zipfile.ZipFile):
    """Archivos del paquete, abriendo los ZIP internos (2016–2018 los anida)."""
    for name in archive.namelist():
        if name.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(archive.read(name))) as inner:
                yield from ((n, inner.read(n)) for n in inner.namelist() if not n.endswith("/"))
        elif not name.endswith("/"):
            yield name, archive.read(name)


def microdata_rows(body: bytes) -> list[dict]:
    """Registros de microdatos TIC de un paquete, sin importar su anidamiento o separador."""
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        for name, raw in _members(archive):
            low = name.lower()
            if low.endswith(".csv") and "tabulado" not in low and ("bdd" in low or "tic_20" in low):
                text = raw.decode("utf-8-sig", errors="replace")
                sample = text[:2000]
                delimiter = ";" if sample.count(";") > sample.count(",") else ","
                reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
                return [
                    {k.strip().strip('"'): (v or "").strip() for k, v in r.items()} for r in reader
                ]
    raise ValueError("Paquete TIC sin microdatos CSV")


def harmonized_shares(rows: list[dict]) -> list[dict]:
    """Proporción expandida de empresas que responden «sí» a cada concepto, por año.

    Denominador: total de empresas expandidas del año, como en los cuadros oficiales del INEC
    (una respuesta en blanco no cuenta como «sí»); `observaciones` registra las respuestas
    válidas. Desagregación por total, sector y tamaño de empresa."""
    if not rows:
        return []
    scheme = "nuevo" if "tic2_2a" in rows[0] else "antiguo"
    sums: dict[tuple, list[Decimal]] = defaultdict(lambda: [Decimal(0), Decimal(0), 0])
    for row in rows:
        weight = Decimal(row["f_exp"].replace(",", ".") or "0")
        if weight <= 0:
            continue
        year = int(row.get("Año") or row.get("anio") or 0)
        groups = [("total", "Total Nacional"), ("sector", row.get("des_sector") or "")]
        groups.append(("tamano", row.get("des_tamano") or ""))
        for concept, (old, new, _) in HARMONIZED.items():
            answer = row.get(new if scheme == "nuevo" else old, "")
            for dimension, category in groups:
                bucket = sums[(year, concept, dimension, category)]
                bucket[1] += weight
                bucket[2] += answer in {"1", "2"}
                if answer == "1":
                    bucket[0] += weight
    return [
        {
            "anio": year,
            "concepto": concept,
            "indicador": HARMONIZED[concept][2],
            "dimension": dimension,
            "categoria": category,
            "valor": float(yes / total),
            "empresas_expandidas": float(total),
            "observaciones": n,
            "esquema": scheme,
        }
        for (year, concept, dimension, category), (yes, total, n) in sorted(sums.items())
        if total > 0 and category
    ]


SECTORS = {"Total Nacional", "Manufactura", "Minería", "Comercio", "Construcción", "Servicios"}


def official_investment(raw: bytes, edition_year: int) -> dict[tuple[int, str], float]:
    """Proporción oficial de empresas con inversión en TIC (cuadro 1-A) por año y sector.

    Admite los formatos de todas las ediciones: decimal o porcentaje, y en 2016–2018 los tres
    años en filas sucesivas bajo cada sector."""
    rows, style = _rows(raw)
    if not any(re.search(r"\d\s*%$", c.strip()) for r in rows for c in r):
        # Formato decimal sin «%» (2024): el lector de cuadros ya identifica cada columna.
        return {
            (edition_year, r["categoria"]): r["valor"]
            for r in parse_table(raw, "1A", "")
            if r["unidad"] == "proporcion" and "inversi" in r["indicador"].lower()
        }
    result, category, year = {}, None, edition_year
    for row in rows:
        cells = [c.strip() for c in row]
        named = next((c for c in cells if c in SECTORS or c == "Total"), None)
        if named:
            category = "Total Nacional" if named == "Total" else named
        stated = next((c for c in cells if re.fullmatch(r"20\d\d", c)), None)
        year = int(stated) if stated else (year if not named else edition_year)
        shares = [v for c in cells if c.endswith("%") and (v := _number(c, style)) is not None]
        if category and shares:
            result.setdefault((year, category), shares[0])
    return result


def process_tic_series(root: Path | None = None, destino: Path | None = None) -> dict:
    """Serie armonizada 2016–2024 desde los microdatos de todas las ediciones descargadas."""
    root = root or config.DATOS / "crudo/inec/enesem"
    destino = destino or config.DATOS / "plata/historico/inec/enesem_tic"
    records, editions = [], []
    for relative in SERIES_FILES:
        path = root / relative
        if not path.is_file():
            continue
        body = path.read_bytes()
        rows = microdata_rows(body)
        shares = harmonized_shares(rows)
        computed = {
            (r["anio"], r["categoria"]): r["valor"]
            for r in shares
            if r["concepto"] == "inversion_tic" and r["dimension"] in {"total", "sector"}
        }
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            table = next(raw for name, raw in _members(archive) if re.search(r"C1-?A\.csv$", name))
        official = official_investment(table, min(r["anio"] for r in shares))
        differences = [abs(official[key] - computed[key]) for key in official if key in computed]
        # Los cuadros publican el porcentaje con un decimal: tolerancia de media décima.
        if not differences or max(differences) > 0.0006:
            raise ValueError(f"{relative}: la serie no reproduce el cuadro 1-A oficial")
        records += shares
        editions.append(
            {
                "archivo": relative,
                "sha256": hashlib.sha256(body).hexdigest(),
                "anios": sorted({r["anio"] for r in shares}),
                "registros_microdatos": len(rows),
                "esquema": shares[0]["esquema"] if shares else None,
                "validacion_cuadro_1A": {
                    "comparaciones": len(differences),
                    "diferencia_maxima": round(max(differences), 6),
                },
            }
        )
    result = {
        "fuente": "INEC, ENESEM, módulo TIC (microdatos con factor de expansión)",
        "licencia": LICENSE,
        "metodo": (
            "Proporción expandida de empresas con respuesta «sí» sobre el total expandido del año, "
            "conceptos armonizados por pregunta equivalente entre cuestionarios"
        ),
        "poblacion": "Empresas medianas y grandes del marco de ENESEM de cada año",
        "conceptos": {
            k: {"codigo_2016_2021": v[0], "codigo_2022_2024": v[1], "indicador": v[2]}
            for k, v in HARMONIZED.items()
        },  # fmt: skip
        "ediciones": editions,
        "registros": records,
    }
    destino.mkdir(parents=True, exist_ok=True)
    target = destino / "serie.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(target)
    return {k: v for k, v in result.items() if k != "registros"} | {
        "registros": len(records),
        "destino": str(target),
    }
