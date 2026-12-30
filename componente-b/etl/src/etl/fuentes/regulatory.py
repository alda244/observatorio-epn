"""Contexto regulatorio agregado. No publica RUC ni atribuye magnitudes a empresas."""

import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from html import unescape
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from etl import config


def internet_counts(path: Path):
    data, excluded = [], []
    with path.open(encoding="latin1") as source:
        reader = csv.reader(source)
        if "Internet Móvil" not in next(reader)[0]:
            raise ValueError("Serie de internet inesperada")
        for row in reader:
            if len(row) != 4 or not all(value.isdecimal() for value in row[1:]):
                excluded.append(row[0] if row else None)
                continue
            data.append(
                dict(periodo=row[0], cuentas_moviles=int(row[1]), cuentas_fijas=int(row[2]))
            )
    return dict(datos=data, periodos_excluidos_por_formato=excluded)


def eps_counts(path: Path, cohort: set[str]):
    groups = Counter()
    linked = set()
    keys = set()
    duplicates = 0
    missing = 0
    with ZipFile(path) as archive, archive.open("2026.txt") as raw:
        reader = csv.reader(TextIOWrapper(raw, encoding="utf-8-sig"), delimiter="\t")
        header = next(reader)
        if len(header) != 14 or not header[-1].endswith(".RUC") or header[0] != "FECHA CORTE":
            raise ValueError("Estructura SEPS inesperada")
        for row in reader:
            if len(row) != 14:
                raise ValueError("Fila SEPS incompleta")
            day = datetime.strptime(row[0], "%Y-%m-%d").date().isoformat()
            ruc = row[-1].strip()
            if not re.fullmatch("[0-9]{13}", ruc):
                missing += 1
                continue
            if ruc in cohort:
                linked.add(ruc)
            key = (day, ruc)
            if key in keys:
                duplicates += 1
                continue
            keys.add(key)
            groups[day, row[1], row[2]] += 1
    return dict(
        datos=[
            dict(corte=d, estado=e, sector=s, organizaciones=n)
            for (d, e, s), n in sorted(groups.items())
        ],
        ruc_vinculados=len(linked),
        sin_ruc_valido=missing,
        duplicados=duplicates,
    )


def bank_counts(path: Path):
    html = path.read_text()
    data = []
    for index, kind in enumerate(("privados_nacionales", "privados_extranjeros", "publicos"), 1):
        match = re.search(
            rf'id="elementor-tab-content-937{index}"[^>]*>\s*<table.*?</table>', html, re.S
        )
        if not match:
            raise ValueError("Catastro de bancos sin sección esperada")
        cells = re.findall(r"<td[^>]*>(.*?)</td>", match[0], re.S)
        names = {unescape(re.sub("<[^>]+>", "", cell)).strip() for cell in cells}
        names.discard("")
        if not names:
            raise ValueError("Sección de bancos vacía")
        data.append(dict(tipo=kind, entidades=len(names)))
    return dict(datos=data)


def build_context():
    from sqlalchemy import create_engine, text

    engine = create_engine(config.database_url())
    try:
        with engine.connect() as connection:
            cohort = set(connection.scalars(text("SELECT ruc FROM public.v_ficha_empresa")))
    finally:
        engine.dispose()
    if len(cohort) != 14080:
        raise ValueError("Cohorte incompleta")
    root = config.CRUDO / "reguladores"
    resources = {
        "arcotel": (
            "internet.csv",
            internet_counts,
            json.loads((root / "arcotel.json").read_text())["result"]["resources"][0]["url"],
            "Creative Commons Non-Commercial (Any)",
        ),
        "seps": (
            "organizaciones2026",
            lambda path: eps_counts(path, cohort),
            "https://estadisticas.seps.gob.ec/?sdm_process_download=1&download_id=3290",
            None,
        ),
        "bancos": (
            "bancos.html",
            bank_counts,
            "https://www.superbancos.gob.ec/bancos/catastro-publico/",
            None,
        ),
    }
    output = {}
    for key, (filename, parse, url, license_title) in resources.items():
        path = root / filename
        output[key] = dict(
            origen=url,
            licencia=license_title,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            **parse(path),
        )
    target = config.PLATA / "historico/reguladores/contexto.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(output, ensure_ascii=False, indent=2))
    temporary.replace(target)
    print(
        json.dumps(
            {
                key: dict(
                    filas=len(row["datos"]),
                    **{k: v for k, v in row.items() if k not in ("datos", "origen")},
                )
                for key, row in output.items()
            }
        )
    )
