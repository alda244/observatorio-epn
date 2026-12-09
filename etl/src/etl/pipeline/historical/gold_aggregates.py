"""Cohort-only aggregates with explicit coverage and common-panel membership."""

from __future__ import annotations

from decimal import Decimal, localcontext
from itertools import groupby
from pathlib import Path

import polars as pl
import pyarrow as pa

from etl.pipeline.historical.consolidation import parse_exact
from etl.pipeline.historical.gold_io import RATIO, VALUE, RowsWriter, stored_decimal

AGGREGATE = pa.schema(
    [
        ("categoria_referencia", pa.string()),
        ("anio", pa.int64()),
        ("concept", pa.string()),
        ("scope", pa.string()),
        ("unit", pa.string()),
        ("panel", pa.string()),
        ("cohort_companies", pa.int64()),
        ("panel_companies", pa.int64()),
        ("observed_company_years", pa.int64()),
        ("reported_values", pa.int64()),
        ("eligible_values", pa.int64()),
        ("sum_reported", VALUE),
        ("sum_reported_exact", pa.string()),
        ("sum_eligible", VALUE),
        ("sum_eligible_exact", pa.string()),
        ("coverage_cohort", RATIO),
        ("coverage_observed", RATIO),
        ("coverage_panel", RATIO),
        ("source_partition", pa.string()),
    ]
)
HHI = pa.schema(
    [
        ("categoria_referencia", pa.string()),
        ("anio", pa.int64()),
        ("panel", pa.string()),
        ("indicator", pa.string()),
        ("formula_version", pa.string()),
        ("value", RATIO),
        ("status", pa.string()),
        ("reason", pa.string()),
        ("denominator_sales", VALUE),
        ("denominator_sales_exact", pa.string()),
        ("companies", pa.int64()),
        ("population", pa.string()),
        ("source_partition", pa.string()),
    ]
)


def common_members(
    stage: Path, years: list[int], observed: pl.DataFrame
) -> tuple[set, pl.DataFrame]:
    common = set(
        observed.group_by("expediente")
        .agg(pl.col("anio").n_unique().alias("years"))
        .filter(pl.col("years") == len(years))["expediente"]
        .to_list()
    )
    frames = [
        pl.scan_parquet(stage / f"medida_conciliada/{year}.parquet")
        .filter(pl.col("ratio_eligible"))
        .select("expediente", "anio", "concept", "scope", "unit")
        for year in years
    ]
    variable = (
        pl.concat(frames)
        .group_by("expediente", "concept", "scope", "unit")
        .agg(pl.col("anio").n_unique().alias("years"))
        .filter(pl.col("years") == len(years))
        .collect(engine="streaming")
    )
    return common, variable.sort("expediente", "concept", "scope", "unit")


def materialize_aggregates(
    stage: Path,
    years: list[int],
    cohort: pl.DataFrame,
    observed: pl.DataFrame,
    common: set,
    variable: pl.DataFrame,
    provenance: dict,
) -> None:
    category = dict(cohort.select("expediente", "categoria_referencia").iter_rows())
    cohort_counts = {r[0]: r[1] for r in cohort.group_by("categoria_referencia").len().iter_rows()}
    variable_members: dict = {}
    for row in variable.iter_rows(named=True):
        key = (row["concept"], row["scope"], row["unit"])
        variable_members.setdefault(key, set()).add(row["expediente"])
    definitions = (
        pl.concat(
            [
                pl.scan_parquet(stage / f"medida_conciliada/{year}.parquet").select(
                    "concept", "scope", "unit"
                )
                for year in years
            ]
        )
        .unique()
        .collect(engine="streaming")
    )
    keys = sorted(set(definitions.iter_rows()) | {("ventas", "sales_revenue", "USD_nominal")})
    expected = [(cat, *key) for cat in sorted(cohort_counts) for key in keys]
    all_members = set(category)
    for year in years:
        source = stage / f"medida_conciliada/{year}.parquet"
        frame = (
            pl.read_parquet(source)
            .join(
                cohort.select("expediente", "categoria_referencia"), on="expediente", validate="m:1"
            )
            .sort("categoria_referencia", "concept", "scope", "unit", "expediente")
        )
        observed_members = set(observed.filter(pl.col("anio") == year)["expediente"].to_list())
        with (
            RowsWriter(
                stage / f"agregado_cohorte/{year}.parquet", AGGREGATE, provenance
            ) as aggregates,
            RowsWriter(stage / f"indicador_categoria/{year}.parquet", HHI, provenance) as hhi,
        ):

            def keyfn(r):
                return (r["categoria_referencia"], r["concept"], r["scope"], r["unit"])

            grouped = iter(groupby(frame.iter_rows(named=True), keyfn))
            group_key, group_rows = next(grouped, (None, None))
            for key in expected:
                records = list(group_rows) if group_key == key else []
                if group_key == key:
                    group_key, group_rows = next(grouped, (None, None))
                for panel, members in (
                    ("disponible", all_members),
                    ("comun_observado", common),
                    ("comun_variable", variable_members.get(key[1:], set())),
                ):
                    subset = [r for r in records if r["expediente"] in members]
                    values = [
                        parse_exact(r["value_exact"])
                        for r in subset
                        if r["value_exact"] is not None
                    ]
                    eligible = [
                        parse_exact(r["value_exact"])
                        for r in subset
                        if r["ratio_eligible"] and r["value_exact"] is not None
                    ]
                    with localcontext() as ctx:
                        ctx.prec = 80
                        total = sum(values, Decimal(0)) if values else None
                        good_total = sum(eligible, Decimal(0)) if eligible else None
                        ncohort = cohort_counts[key[0]]
                        panel_count = sum(1 for exp in members if category[exp] == key[0])
                        nobs = sum(
                            1
                            for exp in members
                            if category[exp] == key[0] and exp in observed_members
                        )
                        aggregates.append(
                            {
                                "categoria_referencia": key[0],
                                "anio": year,
                                "concept": key[1],
                                "scope": key[2],
                                "unit": key[3],
                                "panel": panel,
                                "cohort_companies": ncohort,
                                "panel_companies": panel_count,
                                "observed_company_years": nobs,
                                "reported_values": len(values),
                                "eligible_values": len(eligible),
                                "sum_reported": stored_decimal(total),
                                "sum_reported_exact": str(total) if total is not None else None,
                                "sum_eligible": stored_decimal(good_total),
                                "sum_eligible_exact": str(good_total)
                                if good_total is not None
                                else None,
                                "coverage_cohort": stored_decimal(
                                    Decimal(len(eligible)) / ncohort, 12, True
                                ),
                                "coverage_observed": stored_decimal(
                                    Decimal(len(eligible)) / nobs, 12, True
                                )
                                if nobs
                                else None,
                                "coverage_panel": stored_decimal(
                                    Decimal(len(eligible)) / panel_count, 12, True
                                )
                                if panel_count
                                else None,
                                "source_partition": f"medida_conciliada/{year}.parquet",
                            }
                        )
                        if key[1:3] == ("ventas", "sales_revenue"):
                            reason = (
                                "negative_sales"
                                if any(v < 0 for v in eligible)
                                else "nonpositive_or_missing_denominator"
                                if good_total is None or good_total <= 0
                                else None
                            )
                            result = (
                                sum(((v / good_total) ** 2 for v in eligible), Decimal(0))
                                if reason is None
                                else None
                            )
                            hhi.append(
                                {
                                    "categoria_referencia": key[0],
                                    "anio": year,
                                    "panel": panel,
                                    "indicator": "concentracion_hhi_cohorte",
                                    "formula_version": provenance["rule_version"],
                                    "value": stored_decimal(result, 12, True),
                                    "status": "calculated" if result is not None else "unavailable",
                                    "reason": reason,
                                    "denominator_sales": stored_decimal(good_total),
                                    "denominator_sales_exact": str(good_total)
                                    if good_total is not None
                                    else None,
                                    "companies": len(eligible),
                                    "population": "selected_SCvs_cohort_not_national_market",
                                    "source_partition": f"medida_conciliada/{year}.parquet",
                                }
                            )
