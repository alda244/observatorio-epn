"""Read-only audit of recovered sources, coverage and source-specific variables."""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq

from etl import config
from etl.common import guardar_json, log, sha256_archivo
from etl.pipeline.historical.recovery import DIMENSIONS, QUALITY, STATUS, coverage_matrix
from etl.pipeline.historical.shared import write_parquet


def resolve_path(path: str) -> Path:
    result = Path(path)
    return result if result.is_absolute() else config.ETL / result


def source_group(source_id: str) -> str:
    if "rechazados" in source_id:
        return "quarantine"
    if source_id.startswith("bronze/"):
        return "original_editions"
    if "estados_financieros" in source_id:
        return "balances"
    if "rankings/" in source_id:
        return "ranking"
    return "bi" if "bi_ranking" in source_id else "snapshot"


def profile_matrix(matrix: pl.DataFrame, source_id: str) -> list[dict]:
    variables = [c for c in matrix.columns if c not in DIMENSIONS + QUALITY]
    if not variables:
        return []
    rows = []
    # One source at a time; all variables, including rare accounts, are retained.
    counts = matrix.select(
        *[
            (pl.col(c) == state).sum().alias(f"{i}:{state}")
            for i, c in enumerate(variables)
            for state in STATUS
        ]
    ).row(0, named=True)
    for i, name in enumerate(variables):
        row = {"source_id": source_id, "variable": name, "observations": matrix.height}
        for state, label in STATUS.items():
            row[label] = counts[f"{i}:{state}"]
        row["reported_or_derived"] = sum(counts[f"{i}:{s}"] for s in (1, 2, 3, 4))
        row["bad_status_cells"] = matrix.height - sum(counts[f"{i}:{s}"] for s in STATUS)
        rows.append(row)
    return rows


def panel_summary(keys: pl.DataFrame, current: pl.DataFrame, cohort: pl.DataFrame) -> dict:
    unique = keys.unique(["expediente", "anio"])
    eligible = current.unique(["expediente", "anio"])
    grid = cohort.select("expediente", "categoria_referencia").join(
        pl.DataFrame({"anio": list(range(2012, 2026))}), how="cross"
    )
    present = grid.join(
        unique.with_columns(pl.lit(True).alias("observed")), on=["expediente", "anio"], how="left"
    )
    return {
        "unique_company_year_all_editions": unique.height,
        "unique_company_year_current_accepted": eligible.height,
        "only_other_editions_or_quarantine": unique.join(
            eligible, on=["expediente", "anio"], how="anti"
        ).height,
        "theoretical_company_year": grid.height,
        "missing_company_year": grid.height - unique.height,
        "by_year": present.group_by("anio")
        .agg(pl.col("observed").count().alias("observed"))
        .sort("anio")
        .to_dicts(),
        "by_category": present.group_by("categoria_referencia")
        .agg(pl.col("observed").count().alias("observed"), pl.len().alias("theoretical"))
        .sort("categoria_referencia")
        .to_dicts(),
        "years_per_company": unique.group_by("expediente")
        .len()
        .group_by("len")
        .len(name="companies")
        .sort("len")
        .to_dicts(),
    }


def audit_recovery(root: Path, cohort_path: Path, destination: Path) -> dict:
    root, destination = root.resolve(), destination.resolve()
    if destination.is_relative_to(root) or root.is_relative_to(destination):
        raise ValueError(
            "La auditoría debe escribirse en un directorio separado de la recuperación"
        )
    if any(destination.is_relative_to(p.resolve()) for p in (config.CRUDO, config.PLATA)):
        raise ValueError("Bronze y Plata son inmutables para la auditoría")
    manifest = json.loads((root / "resumen.json").read_text())
    if manifest["status"] != "extracted_sources_with_coverage_not_gold":
        raise ValueError("Recuperación incompleta")
    cohort = pl.read_parquet(cohort_path)
    errors, results, profiles, temporal, current, observation_grids = [], [], [], [], [], []
    warnings, supplemental_dictionary = [], []
    if sha256_archivo(cohort_path) != manifest["cohort_sha256"]:
        errors.append("cohort_hash")
    if cohort.height != manifest["cohort_rows"]:
        errors.append("cohort_count")
    for item in manifest["sources"]:
        sid = item["source_id"]
        log.info("Auditando %s", sid)
        path, source, matrix_path = (
            resolve_path(item[k]) for k in ("output", "source", "coverage")
        )
        local_errors = []
        for file, expected, label in (
            (path, item["output_sha256"], "output"),
            (source, item["source_sha256"], "source"),
        ):
            if sha256_archivo(file) != expected:
                local_errors.append(label + "_hash")
        metadata = pq.read_metadata(path)
        schema = pl.read_parquet_schema(path)
        fields = [c for c in DIMENSIONS + QUALITY if c in schema]
        frame = pl.read_parquet(path, columns=fields)
        if frame.height != item["rows"] or metadata.num_rows != item["rows"]:
            local_errors.append("rows")
        if frame["source_record"].n_unique() != frame.height:
            local_errors.append("observation_locator")
        if frame.join(cohort.select("expediente"), on="expediente", how="anti").height:
            local_errors.append("outside_cohort")
        category = frame.join(
            cohort.select("expediente", "categoria_referencia"),
            on="expediente",
            how="left",
            suffix="_expected",
        )
        if category.filter(
            ~pl.col("categoria_referencia").eq_missing(pl.col("categoria_referencia_expected"))
        ).height:
            local_errors.append("reference_category")
        matrix = pl.read_parquet(matrix_path)
        if (
            matrix.height != frame.height
            or matrix["source_record"].to_list() != frame["source_record"].to_list()
        ):
            local_errors.append("coverage_rows_or_locator")
        shared_dimensions = [c for c in fields if c in matrix.columns]
        if not frame.select(shared_dimensions).equals(matrix.select(shared_dimensions)):
            local_errors.append("coverage_dimensions")
        provenance = json.loads(metadata.metadata[b"observatorio.provenance"])
        matrix_provenance = json.loads(
            pq.read_metadata(matrix_path).metadata[b"observatorio.provenance"]
        )
        if (
            matrix_provenance["cohort_sha256"] != manifest["cohort_sha256"]
            or matrix_provenance["source_sha256"] != item["source_sha256"]
        ):
            local_errors.append("coverage_provenance")
        if (
            provenance["cohort_sha256"] != manifest["cohort_sha256"]
            or provenance["source_sha256"] != item["source_sha256"]
        ):
            local_errors.append("provenance")
        variable_profiles = profile_matrix(matrix, sid)
        if len(variable_profiles) != item["variables"] or any(
            p["bad_status_cells"] for p in variable_profiles
        ):
            local_errors.append("coverage_variables_or_states")
        profiles.extend(variable_profiles)
        omitted = [
            c
            for c in schema
            if c not in matrix.columns
            and c not in DIMENSIONS + QUALITY
            and not c.startswith("raw_")
            and not (c.endswith("_derivado") and schema[c] == pl.Boolean)
        ]
        supplement_path = None
        if omitted:
            original = pl.read_parquet(path, columns=fields + omitted)
            supplement, descriptions = coverage_matrix(
                original, {"id": sid, "edition": provenance["edition"]}
            )
            supplement = supplement.select(*fields, *omitted)
            supplement_path = (
                destination / "cobertura_complementaria" / Path(sid).with_suffix(".parquet")
            )
            write_parquet(supplement, supplement_path, provenance)
            profiles.extend(profile_matrix(supplement, sid))
            supplemental_dictionary.extend(d for d in descriptions if d["variable"] in omitted)
            warnings.append(
                {
                    "source_id": sid,
                    "omitted_variables": omitted,
                    "resolution": "coverage_supplement_from_unchanged_recovered_data",
                }
            )
        duplicate_keys = 0
        if "anio" in frame.columns:
            if frame.filter(
                ~pl.col("anio").is_between(2012, 2025) | pl.col("anio").is_null()
            ).height:
                local_errors.append("fiscal_year")
            keys = frame.select("expediente", "anio")
            duplicate_keys = keys.height - keys.unique().height
            temporal.append(keys)
            if source_group(sid) in ("balances", "ranking", "bi"):
                current.append(keys)
            observed = frame.group_by("expediente", "anio").len(name="actual")
        else:
            observed = (
                frame.group_by("expediente")
                .len(name="actual")
                .with_columns(pl.lit(None, dtype=pl.Int64).alias("anio"))
            )
        observation_grids.append(observed.with_columns(pl.lit(sid).alias("source_id")))
        conflicts = int(frame["ruc_conflict"].sum())
        if conflicts != item["ruc_conflicts"]:
            local_errors.append("ruc_conflicts")
        quality = {
            c: int(frame[c].sum())
            for c in QUALITY
            if c in frame.columns and frame.schema[c] == pl.Boolean
        }
        results.append(
            {
                "source_id": sid,
                "group": source_group(sid),
                "rows": frame.height,
                "duplicate_company_year_rows": duplicate_keys,
                "ruc_conflicts": conflicts,
                "quality": quality,
                "coverage_supplement": str(supplement_path) if supplement_path else None,
                "errors": local_errors,
            }
        )
        errors.extend(f"{sid}:{e}" for e in local_errors)
    for group in ("catalog_references", "scvs_context_references"):
        for path, expected in manifest.get(group, {}).items():
            if sha256_archivo(resolve_path(path)) != expected:
                errors.append("reference_hash:" + path)
    grid = pl.read_parquet(root / "cobertura/empresa_anio_fuente.parquet")
    observed = pl.concat(observation_grids, how="diagonal_relaxed")
    joined = grid.join(
        observed,
        on=["expediente", "anio", "source_id"],
        how="full",
        coalesce=True,
        nulls_equal=True,
    )
    if joined.filter(~pl.col("observaciones").eq_missing(pl.col("actual").fill_null(0))).height:
        errors.append("presence_matrix")
    if (
        grid.height != manifest["coverage_rows"]
        or grid.filter(pl.col("observaciones") == 0).height != manifest["missing_observations"]
    ):
        errors.append("presence_matrix_counts")
    profile = pl.DataFrame(profiles)
    dictionary = pl.read_parquet(root / "cobertura/diccionario.parquet")
    if supplemental_dictionary:
        dictionary = pl.concat(
            [dictionary, pl.DataFrame(supplemental_dictionary)], how="diagonal_relaxed"
        )
    if dictionary.select("source_id", "variable").unique().height != dictionary.height:
        errors.append("variable_dictionary_key")
    inventory = profile.join(
        dictionary, on=["source_id", "variable"], how="full", coalesce=True, validate="1:1"
    )
    if inventory["observations"].null_count() or inventory["dtype"].null_count():
        errors.append("variable_dictionary_coverage")
    panels = panel_summary(pl.concat(temporal), pl.concat(current), cohort)
    destination.mkdir(parents=True, exist_ok=True)
    provenance = {
        "recovery_manifest": str(root / "resumen.json"),
        "manifest_sha256": sha256_archivo(root / "resumen.json"),
        "gold_generated": False,
    }
    write_parquet(inventory, destination / "variables.parquet", provenance)
    unique = pl.concat(temporal).unique().sort("expediente", "anio")
    write_parquet(unique, destination / "empresa_anio.parquet", provenance)
    summary = {
        "status": ("audited_with_supplements" if warnings else "audited")
        if not errors
        else "audit_failed",
        "sources": results,
        "panel": panels,
        "variables_profiled": inventory.height,
        "distinct_variable_names": inventory["variable"].n_unique(),
        "errors": errors,
        "warnings": warnings,
        "provenance": provenance,
    }
    guardar_json(destination / "resumen.json", summary)
    return summary
