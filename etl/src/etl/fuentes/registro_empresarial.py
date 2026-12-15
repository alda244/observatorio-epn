"""Cruces privados por RUC sobre archivos oficiales seleccionados. Sin expansión de la cohorte."""

import csv
import io
import json
import re
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import polars as pl

from etl import config
from etl.common import sha256_archivo
from etl.procesamiento.shared import write_parquet

LICENSE = "https://creativecommons.org/licenses/by/3.0/ec/"
SRI_LICENSE = "Creative Commons Attribution (version no especificada en el catálogo)"


def sri_rows(path: Path, companies: dict):
    with ZipFile(path) as archive:
        (member,) = archive.infolist()
        if member.filename != path.stem + ".csv" or member.file_size > 512_000_000:
            raise ValueError("Catastro inesperado")
        with archive.open(member) as stream:
            rows = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"), delimiter="|")
            seen = set()
            for row in rows:
                ruc = row["NUMERO_RUC"]
                if ruc not in companies or row["TIPO_CONTRIBUYENTE"] != "SOCIEDAD":
                    continue
                key = ruc, row["NUMERO_ESTABLECIMIENTO"]
                if key in seen or not key[1]:
                    raise ValueError("Establecimiento duplicado o sin identificar")
                seen.add(key)
                yield dict(
                    expediente=companies[ruc],
                    ruc=ruc,
                    establecimiento=key[1],
                    provincia=row["DESCRIPCION_PROVINCIA_EST"],
                    estado=row["ESTADO_ESTABLECIMIENTO"],
                    ciiu=row["CODIGO_CIIU"],
                    estado_contribuyente=row["ESTADO_CONTRIBUYENTE"],
                )


def sercop_rows(package, companies):
    if package["license"] != LICENSE or package["version"] != "1.1":
        raise ValueError("Revisar licencia o versión OCDS")
    for release in package["releases"]:
        suppliers = {
            p["id"] for p in release.get("parties", []) if "supplier" in p.get("roles", [])
        }
        for award in release.get("awards", []):
            # No atribuir el importe conjunto a cada participante.
            if len(award.get("suppliers", [])) != 1 or award.get("status") in {
                "cancelled",
                "unsuccessful",
            }:
                continue
            ref = award["suppliers"][0]["id"]
            match = re.fullmatch(r"EC-RUC-(\d{13})(?:-\d+)?", ref)
            if not match or ref not in suppliers or match[1] not in companies:
                continue
            value = award["value"]
            if value["currency"] != "USD":
                raise ValueError("Moneda no contemplada")
            yield dict(
                expediente=companies[match[1]],
                ruc=match[1],
                ocid=release["ocid"],
                adjudicacion=award["id"],
                fecha=award["date"],
                monto_usd=Decimal(str(value["amount"])),
                estado=award.get("status") or "no_informado",
            )


def integrate(source: str):
    cohort = config.DATOS / "seleccion/cohorte/empresas.parquet"
    frame = pl.read_parquet(cohort, columns=["ruc_referencia", "expediente"])
    companies = {}
    for ruc, expediente in frame.iter_rows():
        if not ruc or not re.fullmatch(r"\d{13}", ruc):
            continue
        if ruc in companies:
            raise ValueError("RUC ambiguo en cohorte")
        companies[ruc] = expediente
    if source not in {"sri", "sercop"}:
        raise ValueError("Fuente desconocida")
    files = sorted(
        (config.CRUDO / source).glob("SRI_RUC_*.zip" if source == "sri" else "ocds-*.json")
    )
    rows = {}
    for path in files:
        if source == "sri":
            records = sri_rows(path, companies)
        else:
            records = sercop_rows(json.loads(path.read_bytes(), parse_float=Decimal), companies)
        for record in records:
            key = (
                (record["ruc"], record["establecimiento"])
                if source == "sri"
                else (record["ocid"], record["adjudicacion"])
            )
            if key in rows and record != rows[key]:
                raise ValueError("Versiones incompatibles para una misma clave")
            rows[key] = record
    if not rows:
        raise ValueError("Sin coincidencias verificadas")
    output = config.PLATA / "historico" / source / "cohorte.parquet"
    provenance = {
        "source": source,
        "scope": "muestra",
        "cohort": sha256_archivo(cohort),
        "files": {p.name: sha256_archivo(p) for p in files},
        "license": LICENSE if source == "sercop" else SRI_LICENSE,
    }
    result = pl.DataFrame(list(rows.values()))
    temporary = output.with_suffix(".tmp")
    write_parquet(result, temporary, provenance)
    temporary.replace(output)
    return {
        "fuente": source,
        "archivos": len(files),
        "filas": result.height,
        "empresas": result["expediente"].n_unique(),
    }
