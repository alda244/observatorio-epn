"""Cruces privados incrementales por RUC sobre archivos oficiales disponibles."""

import csv
import io
import json
import re
import unicodedata
from collections import defaultdict
from datetime import UTC, datetime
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
TRANSFORM_VERSIONS = {"sri": 3, "sercop": 4}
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
    decomposed = unicodedata.normalize("NFKD", value.replace("_", " "))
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
            if len(award.get("suppliers", [])) != 1:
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


def _csv_rows(archive: ZipFile, table: str, year: int):
    name = f"{table}_{year}.csv"
    with archive.open(name) as stream:
        reader = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
        if not reader.fieldnames:
            raise ValueError(f"Tabla OCDS vacía: {name}")
        yield from reader


def sercop_csv_rows(path: Path, companies: dict):
    """Lee el paquete OCDS tabular oficial y aplica RUC antes de ampliar a adjudicaciones."""
    match_ruc = re.compile(r"EC-RUC-(\d{13})(?:-\d+)?$")
    with ZipFile(path) as archive:
        metadata_name = next(n for n in archive.namelist() if n.startswith("metadata_"))
        metadata = next(
            csv.DictReader(io.TextIOWrapper(archive.open(metadata_name), encoding="utf-8-sig"))
        )
        if metadata.get("License") != LICENSE or metadata.get("Version") != "1.1":
            raise ValueError("Revisar licencia o versión OCDS")
        year = int(path.stem.removeprefix("releases_"))

        suppliers = defaultdict(set)
        matched = {}
        for row in _csv_rows(archive, "suppliers", year):
            key = row["ocid"], row["release_id"], row["award_id"]
            suppliers[key].add(row["id"])
            ruc = match_ruc.fullmatch(row["id"])
            if ruc and ruc[1] in companies:
                matched[key] = (ruc[1], companies[ruc[1]], row["name"])
        candidates = {key: value for key, value in matched.items() if len(suppliers[key]) == 1}
        if not candidates:
            return

        candidate_releases = {(key[0], key[1]) for key in candidates}
        releases = {}
        for row in _csv_rows(archive, "releases", year):
            key = row["ocid"], row["id"]
            if key in candidate_releases:
                releases[key] = row

        contracts = defaultdict(dict)
        for row in _csv_rows(archive, "contracts", year):
            key = row["ocid"], row["release_id"], row["awardID"]
            if key in candidates:
                contract = {
                    "id": row.get("id") or None,
                    "titulo": row.get("title") or None,
                    "estado": row.get("status") or None,
                    "fecha_firma": row.get("dateSigned") or None,
                    "inicio": row.get("contractPeriod_startDate") or None,
                    "fin": row.get("contractPeriod_endDate") or None,
                    "monto": Decimal(row["amount"]) if row.get("amount") else None,
                    "moneda": row.get("currency") or None,
                    "monto_usd": (
                        Decimal(row["amount"])
                        if row.get("amount") and row.get("currency") == "USD"
                        else None
                    ),
                }
                contract_key = contract["id"] or f"sin_id:{len(contracts[key])}"
                contracts[key][contract_key] = contract

        for row in _csv_rows(archive, "awards", year):
            key = row["ocid"], row["release_id"], row["id"]
            if key not in candidates:
                continue
            ruc, expediente, supplier_name = candidates[key]
            release = releases.get((row["ocid"], row["release_id"]), {})
            contract_rows = sorted(
                contracts.get(key, {}).values(), key=lambda item: item["id"] or ""
            )
            contract = contract_rows[0] if contract_rows else {}
            amount = row.get("correctedValue_amount") or row.get("amount")
            currency = row.get("correctedValue_currency") or row.get("currency")
            if currency and currency != "USD":
                continue
            release_date = release.get("date") or ""
            yield {
                "expediente": expediente,
                "ruc": ruc,
                "ocid": row["ocid"],
                "adjudicacion": row["id"],
                "release_id": row["release_id"],
                "fecha_version": release_date,
                "fecha_adjudicacion": row.get("date") or None,
                "monto_usd": Decimal(amount) if amount else None,
                "estado": row.get("status") or "no_informado",
                "proveedor": supplier_name,
                "comprador_ruc": release.get("buyer_id"),
                "entidad_contratante": release.get("buyer_name"),
                "fecha_firma_contrato": contract.get("fecha_firma"),
                "contrato_inicio": contract.get("inicio"),
                "contrato_fin": contract.get("fin"),
                "monto_contrato": contract.get("monto"),
                "moneda_contrato": contract.get("moneda"),
                "monto_contrato_usd": contract.get("monto_usd"),
                "titulo_contrato": contract.get("titulo"),
                "estado_contrato": contract.get("estado"),
                "contrato_id": contract.get("id"),
                "contratos": contract_rows,
                "versiones_ocds": 1,
                "anio_paquete": year,
            }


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
        (config.CRUDO / source).glob("SRI_RUC_*.zip" if source == "sri" else "releases_*.zip")
    )
    if source == "sercop":
        files.extend(sorted((config.CRUDO / source).glob("ocds-*.json")))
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
        "transform_version": TRANSFORM_VERSIONS[source],
        "scope": "catastro_nacional_cohorte" if nationwide else "cobertura_parcial_cohorte",
        "cohort": sha256_archivo(cohort),
        "files": file_hashes,
        "license": LICENSE if source == "sercop" else SRI_LICENSE,
    }
    if source == "sri":
        provenance["provinces"] = provinces
        provenance["provinces_expected"] = list(SRI_PROVINCES)
    else:
        provenance["years"] = sorted(
            int(path.stem.removeprefix("releases_")) for path in files if path.suffix == ".zip"
        )
    if output.is_file():
        metadata = pq.read_metadata(output).metadata or {}
        previous = metadata.get(b"observatorio.provenance", b"{}").decode()
        if json.loads(previous) == provenance:
            result = pl.read_parquet(output)
            _persist_records(source, result.to_dicts(), provenance)
            return {
                "fuente": source,
                "archivos": len(files),
                "filas": result.height,
                "empresas": result["expediente"].n_unique(),
                "reutilizado": True,
                "provincias": provinces,
                "anios": provenance.get("years", []),
                "cobertura_provincias": len(provinces),
                "ambito": provenance["scope"],
            }
    rows = {}
    version_ids_by_key = defaultdict(set)
    for path in files:
        if source == "sri":
            records = sri_rows(path, companies)
        elif path.suffix == ".zip":
            records = sercop_csv_rows(path, companies)
        else:
            records = sercop_rows(json.loads(path.read_bytes(), parse_float=Decimal), companies)
        for record in records:
            record["archivo_origen"] = path.name
            record["archivo_sha256"] = file_hashes[path.name]
            key = (
                f"{record['ruc']}:{record['establecimiento']}"
                if source == "sri"
                else f"{record['ocid']}:{record['adjudicacion']}"
            )
            if source == "sercop":
                record.setdefault("versiones_ocds", 1)
                record.setdefault("contratos", [])
                record.setdefault("contrato_id", None)
                version_ids_by_key[key].add(record.get("release_id") or "")
                record["versiones_ocds"] = len(version_ids_by_key[key])
            previous = rows.get(key)
            if previous and source == "sercop":
                previous["versiones_ocds"] = len(version_ids_by_key[key])
                old_version = _version_key(previous)
                new_version = _version_key(record)
                if new_version < old_version:
                    continue
                if new_version == old_version:
                    comparable_fields = record.keys() - {"archivo_origen", "archivo_sha256"}
                    if any(record[field] != previous.get(field) for field in comparable_fields):
                        raise ValueError("Versiones incompatibles para una misma clave OCDS")
                    continue
                for field in (
                    "fecha_firma_contrato",
                    "contrato_inicio",
                    "contrato_fin",
                    "monto_contrato",
                    "moneda_contrato",
                    "monto_contrato_usd",
                    "titulo_contrato",
                    "estado_contrato",
                ):
                    if record.get(field) is None and previous.get(field) is not None:
                        record[field] = previous[field]
                record["contratos"] = _merge_contract_versions(
                    previous.get("contratos", []), record.get("contratos", [])
                )
                if record["contratos"]:
                    contract = record["contratos"][0]
                    record["contrato_id"] = contract.get("id")
                    for field, contract_field in (
                        ("fecha_firma_contrato", "fecha_firma"),
                        ("monto_contrato_usd", "monto_usd"),
                    ):
                        record[field] = contract.get(contract_field) or record.get(field)
            elif previous and record != previous:
                raise ValueError("Versiones incompatibles para una misma clave")
            rows[key] = record
    if not rows:
        raise ValueError("Sin coincidencias verificadas")
    result = pl.DataFrame(list(rows.values()))
    temporary = output.with_suffix(".tmp")
    write_parquet(result, temporary, provenance)
    temporary.replace(output)
    _persist_records(source, list(rows.values()), provenance)
    return {
        "fuente": source,
        "archivos": len(files),
        "filas": result.height,
        "empresas": result["expediente"].n_unique(),
        "reutilizado": False,
        "provincias": provinces,
        "anios": provenance.get("years", []),
        "cobertura_provincias": len(provinces),
        "ambito": provenance["scope"],
    }


def _merge_contract_versions(previous: list[dict], current: list[dict]) -> list[dict]:
    """Unifica releases del mismo proceso/adjudicación por contract.id OCDS."""
    merged = {item.get("id") or f"sin_id:{index}": item for index, item in enumerate(previous)}
    for index, item in enumerate(current):
        key = item.get("id") or f"sin_id:{index}"
        old = merged.get(key, {})
        merged[key] = {
            field: item.get(field) if item.get(field) is not None else old.get(field)
            for field in item.keys() | old.keys()
        }
    return sorted(merged.values(), key=lambda item: item.get("id") or "")


def _persist_records(source: str, records: list[dict], provenance: dict) -> None:
    """Publica en PostgreSQL de forma transaccional e idempotente."""
    from sqlalchemy import create_engine, text

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    import json as json_module

    license_value = provenance["license"]
    with engine.begin() as connection:
        connection.execute(
            text("""CREATE TEMP TABLE registro_empresa_fuente_stage
            (LIKE public.registro_empresa_fuente INCLUDING DEFAULTS) ON COMMIT DROP""")
        )
        for start in range(0, len(records), 500):
            batch = records[start : start + 500]
            stage_insert = text(
                """INSERT INTO registro_empresa_fuente_stage
                (fuente, clave, expediente, ruc, periodo, datos, archivo_origen,
                 archivo_sha256, transform_version, licencia, cobertura)
                VALUES (:fuente, :clave, :expediente, :ruc, :periodo, CAST(:datos AS jsonb),
                        :archivo_origen, :archivo_sha256, :transform_version, :licencia,
                        :cobertura)"""
            )
            connection.execute(
                stage_insert,
                [
                    {
                        "fuente": source,
                        "clave": (
                            f"{row['ruc']}:{row['establecimiento']}"
                            if source == "sri"
                            else f"{row['ocid']}:{row['adjudicacion']}"
                        ),
                        "expediente": row["expediente"],
                        "ruc": row["ruc"],
                        "periodo": row.get("fecha_adjudicacion")
                        or row.get("fecha")
                        or row.get("fecha_version")
                        or row.get("fecha_inicio_actividades"),
                        "datos": json_module.dumps(row, ensure_ascii=False, default=str),
                        "archivo_origen": row["archivo_origen"],
                        "archivo_sha256": row["archivo_sha256"],
                        "transform_version": provenance["transform_version"],
                        "licencia": license_value,
                        "cobertura": provenance["scope"],
                    }
                    for row in batch
                ],
            )
        connection.execute(
            text("""CREATE UNIQUE INDEX registro_empresa_fuente_stage_key
            ON registro_empresa_fuente_stage (fuente, clave)""")
        )
        connection.execute(text("ANALYZE registro_empresa_fuente_stage"))
        connection.execute(
            text("""INSERT INTO public.registro_empresa_fuente
            (fuente, clave, expediente, ruc, periodo, datos, archivo_origen, archivo_sha256,
             transform_version, licencia, cobertura)
            SELECT fuente, clave, expediente, ruc, periodo, datos, archivo_origen,
                   archivo_sha256, transform_version, licencia, cobertura
            FROM registro_empresa_fuente_stage
            ON CONFLICT (fuente, clave) DO UPDATE SET
                expediente=excluded.expediente, ruc=excluded.ruc, periodo=excluded.periodo,
                datos=excluded.datos, archivo_origen=excluded.archivo_origen,
                archivo_sha256=excluded.archivo_sha256,
                transform_version=excluded.transform_version, licencia=excluded.licencia,
                cobertura=excluded.cobertura,
                actualizado_en=now()
            WHERE public.registro_empresa_fuente.datos IS DISTINCT FROM excluded.datos
               OR public.registro_empresa_fuente.archivo_sha256 IS DISTINCT FROM
                  excluded.archivo_sha256
               OR public.registro_empresa_fuente.periodo IS DISTINCT FROM excluded.periodo
               OR public.registro_empresa_fuente.cobertura IS DISTINCT FROM excluded.cobertura
               OR public.registro_empresa_fuente.transform_version IS DISTINCT FROM
                  excluded.transform_version
               OR public.registro_empresa_fuente.licencia IS DISTINCT FROM excluded.licencia""")
        )
        connection.execute(
            text("""DELETE FROM public.registro_empresa_fuente AS target
            WHERE target.fuente=:fuente AND NOT EXISTS (
                SELECT 1 FROM registro_empresa_fuente_stage AS staged
                WHERE staged.fuente=target.fuente AND staged.clave=target.clave
            )"""),
            {"fuente": source},
        )
    engine.dispose()


def _version_key(record: dict) -> tuple[datetime, str]:
    value = record.get("fecha_version") or ""
    if value:
        try:
            instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if instant.tzinfo is None:
                instant = instant.replace(tzinfo=UTC)
            return instant.astimezone(UTC), record.get("release_id", "")
        except ValueError:
            pass
    return datetime.min.replace(tzinfo=UTC), record.get("release_id", "")
