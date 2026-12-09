"""Source adapters and typed candidates using approved historical reconciliation."""

from __future__ import annotations

import json
from datetime import date
from decimal import localcontext
from itertools import groupby
from pathlib import Path

import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq

from etl.contracts.financial_history import BI_MONEY, RATIO_FORMULAS
from etl.pipeline.historical import financial_statements as fs
from etl.pipeline.historical.audit import resolve_path
from etl.pipeline.historical.consolidation import (
    BALANCE_MEASURES,
    BI_TARGETS,
    Candidate,
    parse_exact,
    reconcile_candidates,
)
from etl.pipeline.historical.gold_io import RATIO, VALUE, RowsWriter, identity, stored_decimal

OBSERVATION = pa.schema(
    [
        ("observation_id", pa.string()),
        ("expediente", pa.int64()),
        ("anio", pa.int64()),
        ("source_id", pa.string()),
        ("source_edition", pa.string()),
        ("source_record", pa.int64()),
        ("source_row", pa.int64()),
        ("ramo", pa.string()),
        ("source_sha256", pa.string()),
        ("recovered_path", pa.string()),
        ("categoria_historica", pa.string()),
        ("ciiu_original", pa.string()),
        ("tamano_original", pa.string()),
        ("nombre_original", pa.string()),
        ("ruc_original", pa.string()),
        ("quality_flags", pa.list_(pa.string())),
        ("quarantined", pa.bool_()),
        ("active_edition", pa.bool_()),
    ]
)
MEASURE = pa.schema(
    [
        ("measure_id", pa.string()),
        ("observation_id", pa.string()),
        ("expediente", pa.int64()),
        ("anio", pa.int64()),
        ("concept", pa.string()),
        ("scope", pa.string()),
        ("unit", pa.string()),
        ("value", VALUE),
        ("value_exact", pa.string()),
        ("raw_value", pa.string()),
        ("source_field", pa.string()),
        ("family", pa.string()),
        ("edition", pa.string()),
        ("ramo", pa.string()),
        ("status", pa.string()),
        ("quality_flags", pa.list_(pa.string())),
        ("quarantined", pa.bool_()),
        ("derivation_fields", pa.list_(pa.string())),
        ("active_edition", pa.bool_()),
    ]
)
OFFICIAL = pa.schema(
    [
        ("observation_id", pa.string()),
        ("expediente", pa.int64()),
        ("anio", pa.int64()),
        ("ratio", pa.string()),
        ("unit", pa.string()),
        ("value", RATIO),
        ("value_exact", pa.string()),
        ("raw_value", pa.string()),
        ("status", pa.string()),
        ("family", pa.string()),
        ("edition", pa.string()),
        ("origin", pa.string()),
        ("storage_rounded", pa.bool_()),
        ("formula_reported", pa.string()),
        ("active_edition", pa.bool_()),
    ]
)
RECONCILED = pa.schema(
    [
        ("expediente", pa.int64()),
        ("anio", pa.int64()),
        ("concept", pa.string()),
        ("scope", pa.string()),
        ("unit", pa.string()),
        ("value", VALUE),
        ("value_exact", pa.string()),
        ("status", pa.string()),
        ("selected_measure_id", pa.string()),
        ("candidate_ids", pa.list_(pa.string())),
        ("quality_flags", pa.list_(pa.string())),
        ("ratio_eligible", pa.bool_()),
    ]
)
STOCKS = {
    "activo",
    "activo_corriente",
    "activo_no_corriente",
    "efectivo_equivalentes",
    "inventarios",
    "pasivo",
    "pasivo_corriente",
    "pasivo_no_corriente",
    "patrimonio",
    "capital",
    "capital_suscrito_asignado",
    "deuda_total",
    "deuda_total_c_plazo",
}
RANK_TARGETS = {
    "activo": ("activo", "statement_total"),
    "patrimonio": ("patrimonio", "statement_total"),
    "ventas": ("ventas", "sales_revenue"),
    "ingreso_total": ("ingresos_totales", "total_revenue_reported"),
    "utilidad_neta": ("utilidad_neta", "summary_net_result"),
    "utilidad_ejercicio": ("utilidad_ejercicio", "summary_exercise_result"),
    "utilidad_antes_impuesto": ("utilidad_antes_impuestos", "summary_reported_pretax"),
    "ir_causado": ("impuesto_renta_causado", "ranking_income_tax_caused"),
    "empleados": ("empleados", "reported_persons_not_FTE"),
}


def edition_date(label: str | None) -> str | None:
    if not label or label == "sin_fecha":
        return None
    try:
        return date.fromisoformat(label).isoformat()
    except ValueError:
        months = {
            "ene": 1,
            "feb": 2,
            "mar": 3,
            "abr": 4,
            "may": 5,
            "jun": 6,
            "jul": 7,
            "ago": 8,
            "sep": 9,
            "oct": 10,
            "nov": 11,
            "dic": 12,
        }
        parts = label.lower().strip().split("-")
        if len(parts) == 3 and parts[1][:3] in months:
            try:
                return date(int(parts[2]), months[parts[1][:3]], int(parts[0])).isoformat()
            except ValueError:
                return None
    # An unrecognized label is preserved in observations, never ordered as a date.
    return None


def balance_scope(name: str) -> str:
    if name in {"activo", "pasivo", "patrimonio"}:
        return "statement_total"
    if name == "gasto_personal":
        return "verified_personnel_total"
    return "statement_" + name


def catalogs_for(path: Path) -> dict:
    provenance = json.loads(pq.read_metadata(path).metadata[b"observatorio.provenance"])
    result = {}
    for filename in provenance.get("catalogs", []):
        catalog = fs.read_catalog(Path(filename))
        codes, _, ambiguous = fs.resolve_ramo_codes(catalog)
        for name, label in (
            ("capital_suscrito_asignado", "CAPITAL SUSCRITO Y/O ASIGNADO"),
            ("gasto_personal", "GASTOS DE PERSONAL"),
        ):
            matches = [code for code, text in catalog.items() if fs._normalize_label(text) == label]
            codes[name] = matches[0] if len(matches) == 1 else None
            if len(matches) > 1:
                ambiguous[name] = matches
        result[fs._ramo_number(Path(filename))] = (codes, ambiguous)
    return result


def account_field(schema: dict, code: str | None) -> str | None:
    if code:
        return next(
            (c for c in ("raw_cuenta_" + code, "CUENTA_" + code, "cuenta_" + code) if c in schema),
            None,
        )
    return None


def source_adapter(item: dict, year: int | None, active: bool = True):
    """Yield projected rows only: no copying the thousands of unrelated accounts."""
    path = resolve_path(item["output"])
    scan = pl.scan_parquet(path)
    schema = scan.collect_schema()
    if ("anio" in schema) != (year is not None):
        return
    sid = item["source_id"]
    provenance = json.loads(pq.read_metadata(path).metadata[b"observatorio.provenance"])
    is_balance = "estados_financieros" in sid
    is_bi = "bi_ranking" in sid
    maps = catalogs_for(path) if is_balance else {}
    fields = set(OBSERVATION.names) & set(schema)
    fields |= {
        c
        for c in (
            "source_edition",
            "raw_anio",
            "raw_expediente",
            "ciiu",
            "ciiu_n6",
            "tamano_derivado",
            "nombre",
            "ruc",
            "rejection_reason",
            "motivo_descarte",
            "ingreso_total_no_reportado",
            "utilidad_no_reportada",
            "ruc_conflict",
            "balance_descuadrado",
            "activo_negativo",
            "pasivo_negativo",
            "cifra_invalida",
            "expediente_duplicado",
        )
        if c in schema
    }
    if is_balance:
        fields |= set(BALANCE_MEASURES) & set(schema)
        fields |= {c for c in schema if c in {n + "_derivado" for n in fs.DERIVED_FROM_COMPONENTS}}
        for codes, _ in maps.values():
            fields |= {c for code in codes.values() if (c := account_field(schema, code))}
    elif is_bi:
        fields |= (set(BI_MONEY) | set(RATIO_FORMULAS) | {"n_empleados"}) & set(schema)
    elif "rankings" in sid:
        fields |= set(RANK_TARGETS) & set(schema)
    fields |= {"expediente", "source_record"}
    if year is not None:
        scan = scan.filter(pl.col("anio") == year)
        fields.add("anio")
    frame = scan.select(sorted(fields)).collect(engine="streaming")
    family = (
        "balance"
        if is_balance
        else "bi_original"
        if is_bi and sid.startswith("bronze/")
        else "bi"
        if is_bi
        else "ranking"
    )
    for row in frame.iter_rows(named=True):
        if row.get("source_edition") != provenance.get("edition"):
            raise ValueError("Edición de la fila distinta de la procedencia de fuente")
        for raw_key, expected in (("raw_expediente", row["expediente"]), ("raw_anio", year)):
            if raw_key in row and expected is not None:
                original = parse_exact(
                    str(row[raw_key]) if row[raw_key] is not None else None, employment=True
                )
                if original != expected:
                    raise ValueError(
                        "Identificador/ejercicio original no corresponde a la fila tipada"
                    )
        flags = [
            c
            for c in (
                "ruc_conflict",
                "balance_descuadrado",
                "activo_negativo",
                "pasivo_negativo",
                "cifra_invalida",
                "expediente_duplicado",
            )
            if row.get(c)
        ]
        quarantined = "rechazados" in sid or bool(
            row.get("rejection_reason") or row.get("motivo_descarte")
        )
        oid = identity(sid, item["source_sha256"], row["source_record"])
        observation = {
            "observation_id": oid,
            "expediente": row["expediente"],
            "anio": year,
            "source_id": sid,
            "source_edition": row.get("source_edition"),
            "source_record": row["source_record"],
            "source_row": row.get("source_row"),
            "ramo": row.get("ramo"),
            "source_sha256": item["source_sha256"],
            "recovered_path": str(path),
            "categoria_historica": row.get("categoria_historica"),
            "ciiu_original": row.get("ciiu", row.get("ciiu_n6")),
            "tamano_original": row.get("tamano_derivado"),
            "nombre_original": row.get("nombre"),
            "ruc_original": row.get("ruc_original", row.get("ruc")),
            "quality_flags": flags,
            "quarantined": quarantined,
            "active_edition": active,
        }
        records = []
        if year is not None:
            if is_balance:
                codes, ambiguous = maps.get(str(row.get("ramo")), ({}, {}))
                specs = [
                    (n, n, balance_scope(n))
                    for n in sorted(
                        BALANCE_MEASURES | {"capital_suscrito_asignado", "gasto_personal"}
                    )
                ]
            elif is_bi:
                specs = [(n, *BI_TARGETS.get(n, (n, "bi_reported_" + n))) for n in sorted(BI_MONEY)]
                specs.append(("n_empleados", "empleados", "reported_persons_not_FTE"))
            else:
                specs = [(n, *target) for n, target in RANK_TARGETS.items()]
            for field, concept, scope in specs:
                source_field, token, derivation = field, row.get(field), []
                status = "reported"
                if is_balance:
                    source_field = account_field(schema, codes.get(field)) or field
                    token = row.get(source_field)
                    if field in ambiguous:
                        status = "ambiguous"
                    elif field in fs.DERIVED_FROM_COMPONENTS and row.get(field + "_derivado"):
                        token, status = row.get(field), "derived"
                        derivation = list(fs.DERIVED_FROM_COMPONENTS[field])
                    elif codes.get(field) is None and field in fs.DERIVED_FROM_COMPONENTS:
                        components = fs.DERIVED_FROM_COMPONENTS[field]
                        component_fields = [account_field(schema, codes.get(c)) for c in components]
                        values = [
                            parse_exact(str(row[c])) if c and row.get(c) is not None else None
                            for c in component_fields
                        ]
                        if all(v is not None for v in values):
                            with localcontext() as ctx:
                                ctx.prec = 80
                                token = str(sum(values))
                            status, derivation = "derived", component_fields
                text = str(token) if token is not None else None
                value = parse_exact(text, employment=concept == "empleados")
                if status not in ("ambiguous",):
                    if value is None:
                        status = "invalid" if text and text.strip() else "missing"
                if family == "ranking" and (
                    (field == "ingreso_total" and row.get("ingreso_total_no_reportado"))
                    or (field == "utilidad_neta" and row.get("utilidad_no_reportada"))
                ):
                    status = "source_not_reported"
                if status == "ambiguous":
                    value = None
                local_flags = list(flags)
                stored = stored_decimal(value)
                if value is not None and stored is None:
                    local_flags.append("outside_decimal38_6_exact_storage")
                records.append(
                    {
                        "measure_id": identity(oid, field, concept, scope),
                        "observation_id": oid,
                        "expediente": row["expediente"],
                        "anio": year,
                        "concept": concept,
                        "scope": scope,
                        "unit": "reported_persons" if concept == "empleados" else "USD_nominal",
                        "value": stored,
                        "value_exact": str(value) if value is not None else None,
                        "raw_value": text,
                        "source_field": source_field,
                        "family": family,
                        "edition": edition_date(row.get("source_edition")),
                        "ramo": row.get("ramo"),
                        "status": status,
                        "quality_flags": local_flags,
                        "quarantined": quarantined,
                        "derivation_fields": derivation,
                        "active_edition": active,
                    }
                )
        official = []
        if is_bi and year is not None:
            for name, formula in RATIO_FORMULAS.items():
                token = row.get(name)
                text = str(token) if token is not None else None
                value = parse_exact(text)
                stored = stored_decimal(value, 12, rounded=True)
                official.append(
                    {
                        "observation_id": oid,
                        "expediente": row["expediente"],
                        "anio": year,
                        "ratio": name,
                        "unit": "days" if name.startswith("per_med_") else "coefficient",
                        "value": stored,
                        "value_exact": str(value) if value is not None else None,
                        "raw_value": text,
                        "status": "reported"
                        if value is not None
                        else "missing"
                        if not text
                        else "invalid",
                        "family": family,
                        "edition": edition_date(row.get("source_edition")),
                        "origin": "official_original_token"
                        if family == "bi_original"
                        else "silver_float_copy",
                        "storage_rounded": value is not None and stored != value,
                        "formula_reported": formula,
                        "active_edition": active,
                    }
                )
        yield observation, records, official


def reconcile_partition(source: Path, target: Path, provenance: dict) -> int:
    frame = pl.read_parquet(source).sort("expediente", "concept", "scope", "unit", "measure_id")
    if frame["measure_id"].n_unique() != frame.height:
        raise ValueError("Candidatas duplicadas por localizador/variable")
    with RowsWriter(target, RECONCILED, provenance) as writer:

        def keys(r):
            return (r["expediente"], r["anio"], r["concept"], r["scope"], r["unit"])

        for key, group in groupby(frame.iter_rows(named=True), key=keys):
            records = list(group)
            candidates = [
                Candidate(
                    r["expediente"],
                    r["anio"],
                    r["concept"],
                    r["scope"],
                    r["unit"],
                    parse_exact(r["value_exact"]),
                    r["family"],
                    r["edition"],
                    r["measure_id"],
                    r["status"] if r["active_edition"] else "archived_edition",
                    r["quarantined"],
                    tuple(r["quality_flags"]),
                )
                for r in records
            ]
            result = reconcile_candidates(candidates, stock=key[2] in STOCKS)
            value = result["value"]
            writer.append(
                {
                    "expediente": key[0],
                    "anio": key[1],
                    "concept": key[2],
                    "scope": key[3],
                    "unit": key[4],
                    "value": stored_decimal(value),
                    "value_exact": str(value) if value is not None else None,
                    "status": result["status"],
                    "selected_measure_id": result.get("selected_observation_id"),
                    "candidate_ids": result["observation_ids"],
                    "quality_flags": result.get("quality_flags", []),
                    "ratio_eligible": result.get("ratio_eligible", False),
                }
            )
    return writer.rows
