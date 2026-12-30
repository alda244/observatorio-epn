"""Reproduce INEC ENESEM 2024, Tomo I, cuadro 1-A using poststratified totals."""

import csv
import hashlib
import json
from collections import defaultdict
from decimal import Decimal
from io import TextIOWrapper
from zipfile import ZipFile

from etl import config

VARIABLES = {
    "empresas": None,
    "personal_ocupado": "totalpeoc",
    "remuneraciones_usd": "totremun",
    "produccion_usd": "prodtota",
    "consumo_intermedio_usd": "consint",
    "valor_agregado_usd": "valag",
    "depreciaciones_usd": "deprecia",
    "formacion_bruta_capital_fijo_usd": "fbkf_1",
}


def weighted_totals(rows):
    totals = defaultdict(lambda: dict.fromkeys(VARIABLES, Decimal(0)))
    seen = set()
    for row in rows:
        company = row["id_empresa"]
        section = row["cod_letra"]
        weight = Decimal(row["f_exp"].replace(",", "."))
        if not company or company in seen or not weight.is_finite() or weight <= 0:
            raise ValueError("Identidad o factor de expansión inválido")
        if len(section) != 1 or not section.isalpha():
            raise ValueError("Sección CIIU inválida")
        seen.add(company)
        for name, field in VARIABLES.items():
            value = Decimal(row[field].replace(",", ".")) if field else Decimal(1)
            if not value.is_finite():
                raise ValueError("Magnitud no finita")
            for group in ("TOTAL", section):
                totals[group][name] += value * weight
    return len(seen), totals


def process_survey():
    root = config.CRUDO / "inec/enesem"
    base = root / "BDD_Enesem_TomoI_CSV.zip"
    tables = root / "ENESEM_TomoI_Tabulados_csv.zip"
    with (
        ZipFile(base) as archive,
        archive.open("INEC_Encuesta Estructural Empresarial_Tomo I_2024.csv") as source,
    ):
        size, totals = weighted_totals(
            csv.DictReader(TextIOWrapper(source, encoding="utf-8-sig"), delimiter=";")
        )
    if size != 4630:
        raise ValueError("La muestra difiere del diseño muestral INEC de 2024")
    output = {}
    with (
        ZipFile(tables) as archive,
        archive.open("2024_ENESEM_TomoI_Tabulados_csv/C1-A.csv") as raw,
    ):
        reader = csv.reader(TextIOWrapper(raw, encoding="utf-8-sig"), delimiter=";")
        next(reader)
        header = next(reader)
        if header[2] != "Número empresas" or not header[9].startswith("Formación bruta"):
            raise ValueError("Cuadro 1-A incompatible")
        for row in reader:
            if not row[0] and not row[1]:
                break
            section = row[0] or "TOTAL"
            if section in output or section not in totals:
                raise ValueError("Sección inesperada o duplicada")
            indicators = {}
            for key, cell in zip(VARIABLES, row[2:10], strict=True):
                actual = totals[section][key]
                reference = Decimal(cell.replace(".", "").replace(",", "."))
                delta = abs(actual - reference)
                # Published CSV weights have fewer significant figures than table estimates.
                if delta > max(Decimal("0.0001"), abs(reference) * Decimal("0.0000001")):
                    raise ValueError(f"Fuera de tolerancia {section} {key}: {actual} / {reference}")
                indicators[key] = dict(
                    oficial=str(reference), estimacion=str(actual), diferencia_absoluta=str(delta)
                )
            output[section] = dict(descripcion=row[1], indicadores=indicators)
    if output.keys() != totals.keys() or len(output) != 18:
        raise ValueError("Faltan secciones del cuadro 1-A")
    target = config.PLATA / "historico/inec/enesem/2024.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    result = dict(
        anio=2024,
        muestra=size,
        fuente="https://www.ecuadorencifras.gob.ec/encuesta-a-empresas/",
        cuadro="Tomo I, C1-A",
        metodo="Total postestratificado con f_exp",
        sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (base, tables)},
        datos=output,
    )
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    temp.replace(target)
    print(json.dumps(dict(muestra=size, grupos=len(output), celdas=len(output) * len(VARIABLES))))
