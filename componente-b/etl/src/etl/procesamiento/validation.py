"""Read-only validation of persisted historical Silver, without regeneration."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq

from etl.fuentes import financial_schema as financials
from etl.fuentes import financial_statements as fs
from etl.procesamiento.shared import PLATA_HISTORICO, money_expr


def source_samples(scan: pl.LazyFrame, edition: fs.Edition) -> list[dict]:
    """Compare all preserved raw cells for two diagnostic rows per source file."""
    samples = []
    for path in edition.balances:
        ramo = fs._ramo_number(path)
        rows = (
            scan.filter(pl.col("ramo") == ramo)
            .sort("balance_descuadrado", descending=True)
            .head(2)
            .collect()
            .to_dicts()
        )
        wanted = {r["source_row"]: r for r in rows}
        with path.open(encoding="latin-1", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
            for number, original in enumerate(reader, start=2):
                if number not in wanted:
                    continue
                row = wanted.pop(number)
                differences = [
                    code
                    for code, value in original.items()
                    if code.startswith("CUENTA_")
                    and (row.get("raw_cuenta_" + code.removeprefix("CUENTA_")) or "")
                    != (value or "")
                ]
                samples.append(
                    {
                        "source": path.name,
                        "source_row": number,
                        "expediente": row["expediente"],
                        "raw_differences": differences,
                    }
                )
                if not wanted:
                    break
    return samples


def validate_year(year: int) -> dict:
    path = fs.DESTINO / str(year) / "financieros.parquet"
    quality = json.loads(path.with_name("calidad.json").read_text())
    edition, _ = fs._canonical_edition(year)
    metadata = pq.read_metadata(path)
    provenance = json.loads(metadata.metadata[b"observatorio.provenance"])
    scan = pl.scan_parquet(path)
    schema = scan.collect_schema()
    concepts = [c for c in fs.CONCEPT_LABELS if c in schema]
    counts = (
        scan.select(
            pl.len().alias("rows"),
            pl.col("expediente").n_unique().alias("keys"),
            (pl.col("anio") != year).sum().alias("wrong_year"),
            pl.col("balance_descuadrado").sum().alias("mismatches"),
            (
                (
                    (pl.col("activo") - pl.col("pasivo") - pl.col("patrimonio")).abs()
                    > Decimal(str(financials.TOLERANCIA_BALANCE))
                ).fill_null(False)
                != pl.col("balance_descuadrado")
            )
            .sum()
            .alias("wrong_balance_flag"),
            *[pl.col(c).null_count().alias(c + "_nulls") for c in concepts],
            *[(pl.col(c) == 0).sum().alias(c + "_zeros") for c in concepts],
        )
        .collect()
        .row(0, named=True)
    )
    errors = []
    if counts["rows"] != quality["filas_aceptadas"] or counts["rows"] != metadata.num_rows:
        errors.append("row_count")
    if counts["keys"] != counts["rows"] or counts["wrong_year"]:
        errors.append("identity")
    if counts["wrong_balance_flag"]:
        errors.append("balance_flag")
    if counts["mismatches"] != quality["calidad"]["balance_descuadrado"]:
        errors.append("quality_balance_count")
    if provenance["archivos_balance"] != [p.name for p in edition.balances]:
        errors.append("source_edition")
    newer_inputs = [
        p.name
        for p in (*edition.balances, *edition.catalogs)
        if p.stat().st_mtime > path.stat().st_mtime
    ]
    if newer_inputs:
        errors.append("source_newer_than_output")
    for c in concepts:
        if schema[c] != pl.Decimal(38, 6):
            errors.append("money_type:" + c)
        q = quality["calidad"][c]
        if (counts[c + "_nulls"], counts[c + "_zeros"]) != (q["nulos"], q["ceros"]):
            errors.append("quality_counts:" + c)
    # Source positions and raw account tokens remain available for inspection.
    by_ramo = (
        scan.group_by("ramo")
        .agg(
            pl.len().alias("rows"),
            pl.col("balance_descuadrado").sum().alias("mismatches"),
            (pl.col("capital") == 0).sum().alias("capital_zeros"),
            *[
                pl.col(c + "_derivado").sum().alias(c + "_derived")
                for c in fs.DERIVED_FROM_COMPONENTS
            ],
        )
        .collect()
        .sort("ramo")
        .to_dicts()
    )
    aliases = []
    for ramo, catalog in fs._catalogs_by_ramo(edition.catalogs).items():
        codes, _, ambiguous = fs.resolve_ramo_codes(catalog)
        expressions = []
        for concept, code in codes.items():
            if code and concept in schema and "raw_cuenta_" + code in schema:
                expressions.append(
                    (~pl.col(concept).eq_missing(money_expr("raw_cuenta_" + code)))
                    .sum()
                    .alias(concept)
                )
        for concept, (left, right) in fs.DERIVED_FROM_COMPONENTS.items():
            if left not in schema or right not in schema:
                continue
            expected_flag = (
                pl.col(left).is_not_null() & pl.col(right).is_not_null()
                if codes.get(concept) is None and codes.get(left) and codes.get(right)
                else pl.lit(False)
            )
            expressions.append(
                (pl.col(concept + "_derivado") != expected_flag)
                .sum()
                .alias(concept + "_wrong_derivation_flag")
            )
            expressions.append(
                (
                    pl.col(concept + "_derivado")
                    & ~pl.col(concept).eq_missing(pl.col(left) + pl.col(right))
                )
                .sum()
                .alias(concept + "_wrong_derived_value")
            )
        differences = (
            (scan.filter(pl.col("ramo") == ramo).select(expressions).collect().to_dicts())
            if expressions
            else []
        )
        if differences and any(differences[0].values()):
            errors.append("alias_raw_difference:" + ramo)
        aliases.append(
            {"ramo": ramo, "codes": codes, "ambiguous": ambiguous, "raw_differences": differences}
        )
    samples = source_samples(scan, edition)
    if any(s["raw_differences"] for s in samples):
        errors.append("bronze_sample_difference")
    diagnostics = {}
    if "cuenta_601" in schema:
        diagnostics["capital_zero_with_other_subscribed_capital"] = (
            scan.filter(
                (pl.col("capital") == 0)
                & (pl.col("cuenta_601") != 0)
                & pl.col("ramo").is_in(
                    [
                        ramo
                        for ramo, cat in fs._catalogs_by_ramo(edition.catalogs).items()
                        if fs._normalize_label(cat.get("601")) == "CAPITAL SUSCRITO Y/O ASIGNADO"
                    ]
                )
            )
            .select(pl.len())
            .collect()
            .item()
        )
    if "cuenta_699" in schema:
        diagnostics["mismatch_but_asset_equals_published_liability_equity"] = (
            scan.filter(
                pl.col("balance_descuadrado")
                & (
                    (pl.col("activo") - pl.col("cuenta_699")).abs()
                    <= Decimal(str(financials.TOLERANCIA_BALANCE))
                )
                & pl.col("ramo").is_in(
                    [
                        ramo
                        for ramo, cat in fs._catalogs_by_ramo(edition.catalogs).items()
                        if fs._normalize_label(cat.get("699")) == "TOTAL PASIVO Y PATRIMONIO"
                    ]
                )
            )
            .select(pl.len())
            .collect()
            .item()
        )
    return {
        "year": year,
        "counts": counts,
        "by_ramo": by_ramo,
        "aliases": aliases,
        "provenance": provenance,
        "errors": errors,
        "diagnostics": diagnostics,
        "bronze_samples": samples,
        "output_after_current_code": path.stat().st_mtime >= Path(fs.__file__).stat().st_mtime,
    }


def run() -> dict:
    years = [validate_year(year) for year in fs.ANIOS]
    bi = pl.scan_parquet(PLATA_HISTORICO / "scvs/atributos/bi_ranking.parquet")
    columns = [
        "ingresos_ventas",
        "ingresos_totales",
        "total_gastos",
        "gastos_admin_ventas",
        "costos_ventas_prod",
        "utilidad_an_imp",
        "utilidad_ejercicio",
        "utilidad_neta",
    ]
    coverage = (
        bi.filter(pl.col("anio").is_between(2012, 2025))
        .group_by("anio")
        .agg(
            pl.len().alias("rows"),
            *[pl.col(c).count().alias(c + "_reported") for c in columns],
            *[(pl.col(c) == 0).sum().alias(c + "_zeros") for c in columns],
        )
        .collect()
        .sort("anio")
        .to_dicts()
    )
    return {"years": years, "bi_coverage": coverage, "errors": sum(len(y["errors"]) for y in years)}
