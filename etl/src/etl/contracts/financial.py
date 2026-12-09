"""Adaptador SCVS: reutiliza cuentas y validación financiera existentes."""

import csv
import json
from dataclasses import replace
from importlib.resources import files
from pathlib import Path

import numpy as np
import pandas as pd

from etl.contracts.metadata import Contract
from etl.fuentes import financial_schema as financials


def load_contract() -> Contract:
    data = json.loads(
        files("etl.contracts").joinpath("definitions/scvs_financial_2025_v1.json").read_text()
    )
    # Una única autoridad para las cuentas; no copiar el catálogo a JSON/dbt.
    data["fields"].update(dict.fromkeys(financials.CUENTAS.values(), "number"))
    data["nullable_fields"].extend(row["field"] for row in account_fields() if row["nullable"])
    return Contract.from_dict(data)


def account_fields() -> list[dict]:
    """Metadata exportable a Polars/dbt/CKAN sin inventar cuentas o signos."""
    return [
        {
            "source_code": code,
            "field": field,
            "type": "number",
            "unit": "USD",
            "price_basis": "nominal",
            "nullable": field not in {"activo", "pasivo", "patrimonio"},
        }
        for code, field in financials.CUENTAS.items()
    ]


def validate_frame(frame: pd.DataFrame, contract: Contract | None = None) -> pd.DataFrame:
    contract = contract or load_contract()
    contract.validate()
    expected = load_contract()
    identity = replace(
        contract,
        license_id=expected.license_id,
        license_url=expected.license_url,
        reuse_status=expected.reuse_status,
        reuse_evidence=expected.reuse_evidence,
    )
    if identity != expected:
        raise ValueError("Metadata distinta de la edición SCVS soportada por el adaptador")
    if frame.empty:
        raise ValueError("El dataset financiero no puede estar vacío")
    missing = set(dict(contract.fields)) - set(frame.columns)
    if missing:
        raise ValueError(f"Faltan campos declarados: {sorted(missing)}")
    if not frame["anio"].eq(2025).all():
        raise ValueError("Periodo de filas distinto de edición 2025")
    if frame.duplicated(list(contract.primary_key)).any():
        raise ValueError("Clave empresa/año duplicada")
    for column in ("nombre", "ciiu"):
        values = frame[column]
        if column in contract.nullable_fields:
            values = values.dropna()
        if not values.map(lambda value: isinstance(value, str) and bool(value.strip())).all():
            raise ValueError(f"Identificador textual inválido: {column}")
    for column in financials.CUENTAS.values():
        values = frame[column]
        if not pd.api.types.is_numeric_dtype(values) or pd.api.types.is_bool_dtype(values):
            raise ValueError(f"Tipo monetario inválido: {column}")
        if np.isinf(values.dropna().astype(float)).any():
            raise ValueError(f"Importe no finito: {column}")
    # Se conserva Pandera y su tolerancia; no se cambia el pipeline legacy.
    schema = financials.ESQUEMA.remove_columns(["gasto_personal"])
    return schema.validate(frame, lazy=True)


def verify_manifest(contract: Contract, manifest: Path) -> None:
    """Conciliar la edición con el manifiesto legado, sin reescribirlo."""
    contract.validate()
    with manifest.open(encoding="utf-8", newline="") as stream:
        matches = [
            row for row in csv.DictReader(stream) if row["archivo"] == contract.resource_path
        ]
    if len(matches) != 1:
        raise ValueError("Recurso ausente o ambiguo en manifiesto")
    row = matches[0]
    expected = {
        "url_origen": contract.resource_url,
        "sha256": contract.sha256,
        "fecha_descarga": contract.captured_on,
        "fecha_corte": contract.cutoff_on,
    }
    if any(row[key] != value for key, value in expected.items()):
        raise ValueError("Edición/procedencia no coincide con manifiesto")
