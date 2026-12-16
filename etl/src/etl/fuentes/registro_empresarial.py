"""Cruces privados incrementales por RUC sobre archivos oficiales disponibles."""

import csv
import io
import json
import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import polars as pl
import pyarrow.parquet as pq

from etl import config
from etl.common import sha256_archivo
from etl.procesamiento.shared import write_parquet

LICENSE = "https://creativecommons.org/licenses/by/3.0/ec/"
SRI_LICENSE = "Creative Commons Attribution (version no especificada en el catálogo)"
TRANSFORM_VERSION = 2
SRI_PROVINCES = (
    "Azuay",
    "Bolívar",
    "Cañar",
    "Carchi",
    "Chimborazo",
    "Cotopaxi",
    "El Oro",
    "Esmeraldas",
    "Galápagos",
    "Guayas",
    "Imbabura",
    "Loja",
    "Los Ríos",
    "Manabí",
    "Morona Santiago",
    "Napo",
    "Orellana",
    "Pastaza",
    "Pichincha",
    "Santa Elena",
    "Santo Domingo",
    "Sucumbíos",
    "Tungurahua",
    "Zamora Chinchipe",
)


def _province_key(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return " ".join(
        "".join(char for char in decomposed if not unicodedata.combining(char)).casefold().split()
    )


def sri_rows(path: Path, companies: dict):
    with ZipFile(path) as archive:
        (member,) = archive.infolist()
        if member.filename != path.stem + ".csv" or member.file_size > 8_000_000_000:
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
                    razon_social=row["RAZON_SOCIAL"],
                    establecimiento=key[1],
                    nombre_comercial=row["NOMBRE_FANTASIA_COMERCIAL"],
                    canton=row["DESCRIPCION_CANTON_EST"],
                    parroquia=row["DESCRIPCION_PARROQUIA_EST"],
                    provincia=row["DESCRIPCION_PROVINCIA_EST"],
                    estado=row["ESTADO_ESTABLECIMIENTO"],
                    ciiu=row["CODIGO_CIIU"],
                    actividad_economica=row["ACTIVIDAD_ECONOMICA"],
                    estado_contribuyente=row["ESTADO_CONTRIBUYENTE"],
                    clase_contribuyente=row["CLASE_CONTRIBUYENTE"],
                    fecha_inicio_actividades=row["FECHA_INICIO_ACTIVIDADES"],
                    fecha_actualizacion=row["FECHA_ACTUALIZACION"],
                    obligado_contabilidad=row["OBLIGADO"],
                    agente_retencion=row["AGENTE_RETENCION"],
                    contribuyente_especial=row["ESPECIAL"],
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
    output = config.PLATA / "historico" / source / "cohorte.parquet"
    file_hashes = {p.name: sha256_archivo(p) for p in files}
    province_names = {_province_key(name): name for name in SRI_PROVINCES}
    provinces = (
        sorted(
            {
                province_names.get(
                    _province_key(path.stem.removeprefix("SRI_RUC_")),
                    path.stem.removeprefix("SRI_RUC_"),
                )
                for path in files
            }
        )
        if source == "sri"
        else []
    )
    nationwide = source == "sri" and {_province_key(name) for name in provinces} == {
        _province_key(name) for name in SRI_PROVINCES
    }
    provenance = {
        "source": source,
        "transform_version": TRANSFORM_VERSION,
        "scope": "catastro_nacional_cohorte" if nationwide else "cobertura_parcial_cohorte",
        "cohort": sha256_archivo(cohort),
        "files": file_hashes,
        "license": LICENSE if source == "sercop" else SRI_LICENSE,
    }
    if source == "sri":
        provenance["provinces"] = provinces
        provenance["provinces_expected"] = list(SRI_PROVINCES)
    if output.is_file():
        metadata = pq.read_metadata(output).metadata or {}
        previous = metadata.get(b"observatorio.provenance", b"{}").decode()
        if json.loads(previous) == provenance:
            result = pl.read_parquet(output)
            return {
                "fuente": source,
                "archivos": len(files),
                "filas": result.height,
                "empresas": result["expediente"].n_unique(),
                "reutilizado": True,
                "provincias": provinces,
                "cobertura_provincias": len(provinces),
                "ambito": provenance["scope"],
            }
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
    result = pl.DataFrame(list(rows.values()))
    temporary = output.with_suffix(".tmp")
    write_parquet(result, temporary, provenance)
    temporary.replace(output)
    return {
        "fuente": source,
        "archivos": len(files),
        "filas": result.height,
        "empresas": result["expediente"].n_unique(),
        "reutilizado": False,
        "provincias": provinces,
        "cobertura_provincias": len(provinces),
        "ambito": provenance["scope"],
    }
