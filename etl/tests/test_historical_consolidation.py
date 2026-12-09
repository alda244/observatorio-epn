from dataclasses import replace
from decimal import Decimal

import polars as pl
import pytest

from etl.pipeline.historical.consolidation import (
    Candidate,
    annual_growth,
    parse_exact,
    ratio,
    reconcile_candidates,
)


def candidate(value="100", **kwargs):
    return Candidate(
        1,
        2025,
        "activo",
        "total_asset",
        "USD_nominal",
        Decimal(value) if value is not None else None,
        kwargs.pop("family", "balance"),
        kwargs.pop("edition", "2026-12-05"),
        kwargs.pop("observation_id", "balances:1"),
        **kwargs,
    )


def test_priority_keeps_reported_zero_and_disagreement_provenance():
    rows = [candidate("0"), candidate("90", family="bi_original", observation_id="bi:3")]
    result = reconcile_candidates(rows, stock=True)
    assert result["value"] == 0 and result["status"] == "source_discrepancy"
    assert result["observation_ids"] == ["balances:1", "bi:3"]
    assert result["ratio_eligible"] is False


def test_unknown_scopes_and_contradictory_source_rows_never_silently_merge():
    with pytest.raises(ValueError):
        reconcile_candidates([candidate(), replace(candidate(), scope="current_asset")], True)
    with pytest.raises(ValueError):
        reconcile_candidates([replace(candidate(), scope="")], True)
    result = reconcile_candidates(
        [candidate("100"), candidate("200", observation_id="balances:2")], True
    )
    assert result["value"] is None and result["status"] == "ambiguous_source"


def test_missing_in_latest_edition_does_not_resurrect_old_value():
    result = reconcile_candidates(
        [candidate("90", edition="2026-11-11"), candidate(None, status="missing")], True
    )
    assert result["value"] is None


def test_derivation_is_fallback_and_quarantine_is_never_selected():
    result = reconcile_candidates(
        [
            candidate("70", quarantined=True),
            candidate("80", family="bi_original", observation_id="bi:1"),
        ],
        True,
    )
    assert result["value"] == 80
    result = reconcile_candidates(
        [
            candidate("70", status="ambiguous"),
            candidate("80", family="bi_original", observation_id="bi:1"),
        ],
        True,
    )
    assert result["value"] == 80


def test_exact_parser_handles_employment_without_rounding():
    assert parse_exact("9.00", employment=True) == 9
    assert parse_exact("9.0000001", employment=True) is None
    assert parse_exact("-1", employment=True) is None
    assert parse_exact("NaN") is None
    assert parse_exact("0,00000001") == Decimal("0.00000001")
    assert parse_exact("") is None


def test_no_gap_growth_or_invalid_denominator():
    assert annual_growth(Decimal(200), Decimal(100), 2025, 2023) is None
    assert annual_growth(Decimal(0), Decimal(100), 2025, 2024) == -1
    assert ratio(Decimal(-20), Decimal(100)) == Decimal("-.2")
    assert ratio(Decimal(20), Decimal(-100)) is None
    assert ratio(Decimal(20), Decimal(100), quality_ok=False) is None


def test_nonfinite_or_float_candidate_is_rejected():
    with pytest.raises(ValueError):
        reconcile_candidates([replace(candidate(), value=float("inf"))], True)


def test_planner_records_proposal_without_generating_gold(tmp_path, monkeypatch):
    import json

    from etl.common import sha256_archivo
    from etl.pipeline.historical import consolidation
    from etl.pipeline.historical.consolidation import plan_consolidation

    monkeypatch.setattr(
        consolidation, "feature_coverage", lambda _: pl.DataFrame({"available": [0]})
    )

    recovered, audit, analysis = (tmp_path / name for name in ("recovered", "audit", "analysis"))
    for path in (recovered, audit, analysis):
        path.mkdir()
    (recovered / "resumen.json").write_text('{"status":"extracted_sources_with_coverage_not_gold"}')
    digest = sha256_archivo(recovered / "resumen.json")
    (audit / "resumen.json").write_text(
        json.dumps({"errors": [], "panel": {}, "provenance": {"manifest_sha256": digest}})
    )
    (analysis / "resumen.json").write_text(json.dumps({"provenance": {"manifest_sha256": digest}}))
    result = plan_consolidation(recovered, audit, analysis, tmp_path / "propuesta.json")
    assert result["status"] == "awaiting_methodological_approval_no_gold_generation"
    assert not (tmp_path / "oro").exists()
    with pytest.raises(ValueError):
        plan_consolidation(recovered, audit, analysis, recovered / "resumen.json")


def test_edition_priority_requires_iso_dates():
    with pytest.raises(ValueError):
        reconcile_candidates([candidate(edition="22-oct-2026")], True)


def test_feature_coverage_retains_years_zero_and_missing(tmp_path):
    import json

    from etl.pipeline.historical.consolidation import feature_coverage

    matrix = tmp_path / "matrix.parquet"
    pl.DataFrame({"anio": [2012, 2012, 2013], "ingresos_ventas": [1, 0, 2]}).write_parquet(matrix)
    (tmp_path / "resumen.json").write_text(
        json.dumps(
            {
                "sources": [
                    {"source_id": "scvs/atributos/bi_ranking.parquet", "coverage": str(matrix)}
                ]
            }
        )
    )
    result = feature_coverage(tmp_path).sort("anio")
    assert result["available"].to_list() == [1, 1]
    assert result["zero"].to_list() == [1, 0]
    assert result["missing"].to_list() == [1, 0]
