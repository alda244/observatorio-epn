"""Semantic/lineage audit of an immutable Gold release; no formula execution."""

from collections import Counter
from pathlib import Path

import polars as pl

from etl.common import sha256_archivo
from etl.contracts.financial_history import RATIO_FORMULAS
from etl.pipeline.historical.consolidation import INDICATORS
from etl.pipeline.historical.gold import validate_stage, verify_current


def audit_semantics(destination: Path, fingerprint: str | None = None) -> dict:
    manifest = verify_current(destination)
    if fingerprint is not None and manifest["fingerprint"] != fingerprint:
        raise ValueError("Release differs from approved baseline")
    release = destination / "releases" / manifest["fingerprint"]
    observed = pl.read_parquet(release / "empresa_anio.parquet")
    years = sorted(observed["anio"].unique().to_list())
    quality = validate_stage(release, years, observed.select("expediente", "anio"))
    if quality != manifest["quality"]:
        raise ValueError("Quality counters differ from sealed manifest")
    expected = set(INDICATORS) - {"concentracion_hhi_cohorte"}
    coverage, flags, official, reasons = [], Counter(), Counter(), Counter()
    official_coverage = []
    previous_selected = None
    for year in years:
        measures = pl.scan_parquet(release / f"medida_observada/{year}.parquet")
        observations = pl.scan_parquet(release / f"observacion_fuente/{year}.parquet")
        bad = (
            measures.select("observation_id", "expediente", "anio")
            .join(
                observations.select("observation_id", "expediente", "anio"),
                on=["observation_id", "expediente", "anio"],
                how="anti",
            )
            .select(pl.len())
            .collect(engine="streaming")
            .item()
        )
        if bad:
            raise ValueError(f"Orphan candidate provenance in {year}")
        lost_alerts = (
            measures.select("observation_id", "quality_flags", "quarantined")
            .join(
                observations.select("observation_id", "quality_flags", "quarantined"),
                on="observation_id",
                how="inner",
            )
            .filter(
                (
                    pl.col("quality_flags_right")
                    .list.set_difference(pl.col("quality_flags"))
                    .list.len()
                    > 0
                )
                | (pl.col("quarantined_right") & ~pl.col("quarantined"))
            )
            .select(pl.len())
            .collect(engine="streaming")
            .item()
        )
        if lost_alerts:
            raise ValueError(f"Candidate lost source alerts/quarantine in {year}")
        reconciled = pl.read_parquet(release / f"medida_conciliada/{year}.parquet")
        selected = reconciled.filter(pl.col("selected_measure_id").is_not_null())
        grain = ["expediente", "anio", "concept", "scope", "unit"]
        original = measures.select("measure_id", "value_exact", "quality_flags", *grain).collect(
            engine="streaming"
        )
        joined = selected.join(original, left_on="selected_measure_id", right_on="measure_id")
        if joined.filter(
            ~pl.col("value_exact").eq_missing(pl.col("value_exact_right"))
            | (pl.col("quality_flags").list.sort() != pl.col("quality_flags_right").list.sort())
            | pl.any_horizontal([~pl.col(key).eq_missing(pl.col(key + "_right")) for key in grain])
            | ~pl.col("candidate_ids").list.contains(pl.col("selected_measure_id"))
        ).height:
            raise ValueError(f"Selected values or alerts changed in {year}")
        for row in (
            reconciled.select(pl.col("quality_flags").explode())
            .drop_nulls()
            .group_by("quality_flags")
            .len()
            .iter_rows()
        ):
            flags[row[0]] += row[1]
        current_selected = selected.select(
            pl.col("selected_measure_id").alias("measure_id"),
            "expediente",
            "anio",
            "ratio_eligible",
        )
        eligible = (
            pl.concat([previous_selected, current_selected])
            if previous_selected is not None
            else current_selected
        )
        indicators = pl.read_parquet(release / f"indicador/{year}.parquet")
        if set(indicators["indicator"].unique()) != expected:
            raise ValueError(f"Indicator definitions missing or unexpected in {year}")
        if indicators.filter(
            ((pl.col("status") == "calculated") & pl.col("reason").is_not_null())
            | ((pl.col("status") == "unavailable") & pl.col("reason").is_null())
            | (pl.col("formula_version") != manifest["rule_version"])
        ).height:
            raise ValueError(f"Indicator status/formula inconsistency in {year}")
        operands = (
            indicators.filter(pl.col("status") == "calculated")
            .select("expediente", pl.col("operand_ids").alias("measure_id"))
            .explode("measure_id")
        )
        available = eligible.filter(pl.col("ratio_eligible")).select("expediente", "measure_id")
        if operands.join(available, on=["expediente", "measure_id"], how="anti").height:
            raise ValueError(f"Calculated indicator uses ineligible or foreign operand in {year}")
        summary = indicators.group_by("indicator", "unit", "status").len()
        for name in sorted(expected):
            group = summary.filter(pl.col("indicator") == name)
            expected_unit = (
                "USD_nominal"
                if name in {"variacion_utilidad", "capital_trabajo"}
                else "USD_nominal_per_reported_person"
                if name in {"ventas_por_empleado", "remuneracion_media"}
                else "coefficient"
            )
            if set(group["unit"]) != {expected_unit}:
                raise ValueError(f"Indicator unit differs from approved definition: {name}")
            counts = dict(group.select("status", "len").iter_rows())
            total = sum(counts.values())
            if total != observed.filter(pl.col("anio") == year).height:
                raise ValueError(f"Incomplete company coverage: {year}/{name}")
            coverage.append(
                {
                    "anio": year,
                    "indicator": name,
                    "unit": group["unit"][0],
                    **counts,
                    "observed": total,
                    "coverage": counts.get("calculated", 0) / total,
                }
            )
        for reason, count in (
            indicators.filter(pl.col("reason").is_not_null()).group_by("reason").len().iter_rows()
        ):
            reasons[reason] += count
        ratios = pl.read_parquet(
            release / f"ratio_oficial/{year}.parquet",
            columns=["ratio", "unit", "formula_reported", "origin", "active_edition", "status"],
        )
        if set(ratios["ratio"].unique()) != set(RATIO_FORMULAS):
            raise ValueError(f"Official ratio registry differs in {year}")
        for name, count in ratios.group_by("ratio").len().iter_rows():
            official[name] += count
        if ratios.filter(
            (pl.col("formula_reported") != pl.col("ratio").replace_strict(RATIO_FORMULAS))
            | (
                pl.col("unit")
                != pl.when(pl.col("ratio").str.starts_with("per_med_"))
                .then(pl.lit("days"))
                .otherwise(pl.lit("coefficient"))
            )
        ).height:
            raise ValueError(f"Official ratio definition or unit differs in {year}")
        official_coverage.extend(
            {"anio": year, **row}
            for row in ratios.group_by("ratio", "origin", "active_edition", "status")
            .len()
            .sort("ratio", "origin", "active_edition", "status")
            .to_dicts()
        )
        previous_selected = current_selected
    references = pl.read_parquet(release / "referencias_fuentes.parquet")
    for path, checksum in references.select("path", "sha256").iter_rows():
        if sha256_archivo(Path(path)) != checksum:
            raise ValueError("Persistent wide-account reference changed: " + path)
    return {
        "status": "semantic_lineage_checked_not_loaded",
        "fingerprint": manifest["fingerprint"],
        "quality": quality,
        "indicator_coverage": coverage,
        "unavailable_reasons": dict(sorted(reasons.items())),
        "reconciled_alerts": dict(sorted(flags.items())),
        "official_ratio_rows": dict(sorted(official.items())),
        "official_ratio_coverage": official_coverage,
        "persistent_sources_verified": references.height,
        "scope": "stored definitions, eligibility, keys, lineage and alerts; no recomputation",
    }
