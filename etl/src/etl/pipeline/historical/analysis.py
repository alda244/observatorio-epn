"""Semantic inventory and comparisons; never generate canonical financial values."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq

from etl import config
from etl.common import guardar_json, sha256_archivo
from etl.contracts.financial_history import BI_MONEY, RATIO_FORMULAS
from etl.pipeline.historical.audit import profile_matrix, resolve_path
from etl.pipeline.historical.shared import write_parquet


def variable_role(name: str, label: str | None = None) -> str:
    if name in RATIO_FORMULAS:
        return "ratio_reportado_no_recalculado"
    if name in ("empleados", "n_empleados"):
        return "empleo_reportado"
    text = (label or name).upper()
    for terms, role in (
        (("SUELDO", "SALARIO", "REMUNERA", "BENEFICIO SOCIAL"), "personal"),
        (("IMPUEST", "TRIBUT", "IVA"), "tributacion"),
        (("INGRESO", "VENTAS"), "ingresos_o_ventas_revisar_jerarquia"),
        (("COSTO", "GASTO", "DEPRECI", "AMORTIZA"), "costos_y_gastos"),
        (("UTILIDAD", "GANANCIA", "PÉRDIDA", "PERDIDA"), "resultados"),
        (("CAPITAL", "PATRIMONIO", "RESERVA"), "patrimonio_y_capital"),
        (("PASIVO", "DEUDA", "PAGAR", "OBLIGACION"), "financiamiento"),
        (("ACTIVO", "INVENTARIO", "EFECTIVO", "COBRAR", "INVERSION", "PROPIEDAD"), "activos"),
    ):
        if any(term in text for term in terms):
            return role
    return (
        "cuenta_por_revisar"
        if name.startswith(("cuenta_", "CUENTA_"))
        else "metadato_o_campo_por_revisar"
    )


def compare_measures(left: pl.DataFrame, right: pl.DataFrame, pairs: dict[str, str]) -> list[dict]:
    keys = ["expediente", "anio"]
    if left.select(keys).is_duplicated().any() or right.select(keys).is_duplicated().any():
        return [{"status": "duplicate_keys_requires_review"}]
    joined = left.join(right, on=keys, how="inner", suffix="_right", validate="1:1")
    result = []
    for lcol, rcol in pairs.items():
        rname = rcol + "_right" if rcol in left.columns else rcol
        valid = joined.filter(pl.col(lcol).is_not_null() & pl.col(rname).is_not_null())
        result.append(
            {
                "left_variable": lcol,
                "right_variable": rcol,
                "overlapping_keys": joined.height,
                "both_reported": valid.height,
                "equal_exact": valid.filter(pl.col(lcol) == pl.col(rname)).height,
                "within_cent": valid.filter(
                    (pl.col(lcol) - pl.col(rname)).abs() <= Decimal("0.01")
                ).height,
                "status": "comparison_not_authorization_to_merge",
            }
        )
    return result


def comparisons(root: Path, manifest: dict) -> dict:
    sources = {s["source_id"]: resolve_path(s["output"]) for s in manifest["sources"]}
    bi_path = sources["scvs/atributos/bi_ranking.parquet"]
    bi_columns = [
        "expediente",
        "anio",
        "activos",
        "patrimonio",
        "ingresos_ventas",
        "ingresos_totales",
        "utilidad_an_imp",
        "utilidad_neta",
        "n_empleados",
    ]
    bi = pl.read_parquet(bi_path, columns=bi_columns)
    balance_results, ranking_results = [], []
    for year in range(2012, 2026):
        bpath = sources[f"scvs/estados_financieros/{year}/financieros.parquet"]
        balance = pl.read_parquet(bpath, columns=["expediente", "anio", "activo", "patrimonio"])
        for row in compare_measures(
            balance,
            bi.filter(pl.col("anio") == year),
            {"activo": "activos", "patrimonio": "patrimonio"},
        ):
            balance_results.append({"anio": year, **row})
        rpath = sources[f"scvs/rankings/{year}/ranking.parquet"]
        ranking = pl.read_parquet(
            rpath,
            columns=[
                "expediente",
                "anio",
                "ventas",
                "ingreso_total",
                "utilidad_antes_impuesto",
                "utilidad_neta",
            ],
        )
        for row in compare_measures(
            ranking,
            bi.filter(pl.col("anio") == year),
            {
                "ventas": "ingresos_ventas",
                "ingreso_total": "ingresos_totales",
                "utilidad_antes_impuesto": "utilidad_an_imp",
                "utilidad_neta": "utilidad_neta",
            },
        ):
            ranking_results.append({"anio": year, **row})
    edition = json.loads(pq.read_metadata(bi_path).metadata[b"observatorio.provenance"])["edition"]
    latest_raw = next(
        p
        for sid, p in sources.items()
        if sid.startswith("bronze/") and f"bi_ranking_{edition}.csv" in sid
    )
    raw = pl.read_parquet(latest_raw, columns=["expediente", "anio", "n_empleados"])
    if raw.select("expediente", "anio").is_duplicated().any():
        raise ValueError("BI original con claves duplicadas; no comparar arbitrariamente")
    joined = bi.join(
        raw.rename({"n_empleados": "empleados_originales"}),
        on=["expediente", "anio"],
        how="inner",
        validate="1:1",
    )
    valid_raw = pl.col("empleados_originales").cast(pl.Decimal(38, 6), strict=False)
    employment = (
        joined.group_by("anio")
        .agg(
            pl.len().alias("rows"),
            pl.col("n_empleados").null_count().alias("silver_nulls"),
            (pl.col("n_empleados").is_null() & valid_raw.is_not_null())
            .sum()
            .alias("silver_null_valid_original"),
            (valid_raw.is_not_null() & (valid_raw == valid_raw.floor()) & (valid_raw >= 0))
            .sum()
            .alias("original_nonnegative_integer"),
        )
        .sort("anio")
        .to_dicts()
    )
    return {
        "balance_bi": balance_results,
        "ranking_bi": ranking_results,
        "employment_original_vs_silver": employment,
    }


def analyze_variables(root: Path, audit: Path, destination: Path) -> dict:
    if (
        destination.resolve().is_relative_to(root.resolve())
        or destination.resolve() == audit.resolve()
    ):
        raise ValueError("Use un destino separado de la recuperación y auditoría")
    if any(destination.resolve().is_relative_to(p.resolve()) for p in (config.CRUDO, config.PLATA)):
        raise ValueError("El análisis no modifica Bronze o Plata")
    audit_summary = json.loads((audit / "resumen.json").read_text())
    if audit_summary["errors"]:
        raise ValueError("La auditoría tiene errores pendientes")
    manifest = json.loads((root / "resumen.json").read_text())
    accounts = pl.read_parquet(root / "cobertura/cuentas.parquet")
    bindings = pl.read_parquet(root / "cobertura/homologacion.parquet")
    catalog = {(r["source_id"], r["ramo"], r["codigo"]): r["etiqueta"] for r in accounts.to_dicts()}
    aliases = {(r["source_id"], r["ramo"], r["concepto"]): r for r in bindings.to_dicts()}
    inventory = pl.read_parquet(audit / "variables.parquet")
    supplements = {s["source_id"]: s.get("coverage_supplement") for s in audit_summary["sources"]}
    detailed = []
    for item in manifest["sources"]:
        sid = item["source_id"]
        matrix = pl.read_parquet(resolve_path(item["coverage"]))
        if supplements.get(sid):
            supplement = pl.read_parquet(supplements[sid])
            extra = [c for c in supplement.columns if c not in matrix.columns]
            matrix = matrix.join(
                supplement.select("source_record", *extra),
                on="source_record",
                how="left",
                validate="1:1",
            )
        frames = (
            matrix.partition_by("ramo", as_dict=True)
            if "ramo" in matrix.columns and matrix.height
            else {(None,): matrix}
        )
        for (ramo,), partition in frames.items():
            for record in profile_matrix(partition, sid):
                name, label = record["variable"], None
                if name.startswith(("cuenta_", "CUENTA_")):
                    label = catalog.get((sid, ramo, name.split("_", 1)[1]))
                binding = aliases.get((sid, ramo, name))
                if binding and binding["codigo"]:
                    label = catalog.get((sid, ramo, binding["codigo"]))
                role = variable_role(name, label)
                record.update(
                    {
                        "ramo": ramo,
                        "label": label,
                        "role": role,
                        "comparability": "source_edition_ramo_definition_required"
                        if label or binding
                        else "definition_required_before_cross_source_merge",
                        "gold_use": "candidate_feature"
                        if binding or name in BI_MONEY or name in ("empleados", "n_empleados")
                        else "retain_original_observation",
                        "only_reported_zeros": record["reported_or_derived"] > 0
                        and record["reportado_cero"] == record["reported_or_derived"],
                    }
                )
                detailed.append(record)
    frame = pl.DataFrame(detailed)
    destination.mkdir(parents=True, exist_ok=True)
    provenance = {"manifest_sha256": sha256_archivo(root / "resumen.json"), "gold_generated": False}
    write_parquet(frame, destination / "variables_por_ramo.parquet", provenance)
    comparison = comparisons(root, manifest)
    summary = {
        "status": "proposal_analysis_not_gold",
        "variables_source_profiles": inventory.height,
        "variable_ramo_profiles": frame.height,
        "distinct_variable_names": inventory["variable"].n_unique(),
        "roles": frame.group_by("role")
        .agg(
            pl.len().alias("profiles"),
            pl.col("reported_or_derived").sum().alias("cells_reported_or_derived"),
        )
        .sort("role")
        .to_dicts(),
        "zero_only_profiles": frame.filter(pl.col("only_reported_zeros")).height,
        "comparisons": comparison,
        "provenance": provenance,
    }
    guardar_json(destination / "resumen.json", summary)
    return summary
