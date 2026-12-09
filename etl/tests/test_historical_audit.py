import json
from pathlib import Path

import polars as pl

from etl.pipeline.historical import audit, recovery
from etl.pipeline.historical.analysis import compare_measures
from etl.pipeline.historical.shared import write_parquet


def test_panel_deduplicates_sources_and_editions_without_snapshot_years():
    keys = pl.DataFrame({"expediente": [1, 1, 2], "anio": [2012, 2012, 2025]})
    cohort = pl.DataFrame({"expediente": [1, 2], "categoria_referencia": ["TEC", "G"]})
    result = audit.panel_summary(keys, keys.head(1), cohort)
    assert result["unique_company_year_all_editions"] == 2
    assert result["only_other_editions_or_quarantine"] == 1
    assert result["missing_company_year"] == 26


def test_coverage_invalid_state_is_detected():
    frame = pl.DataFrame({"expediente": [1, 2], "ventas": [1, 9]})
    profile = audit.profile_matrix(frame, "fixture")[0]
    assert profile["bad_status_cells"] == 1
    assert profile["reportado_cero"] == 1


def test_audit_end_to_end_and_checksum_failure(tmp_path, monkeypatch):
    silver = tmp_path / "silver"
    source = silver / "scvs/rankings/2012/ranking.parquet"
    write_parquet(pl.DataFrame({"expediente": [1], "anio": [2012], "ventas": [0]}), source, {})
    cohort = tmp_path / "cohort.parquet"
    pl.DataFrame({"expediente": [1], "categoria_referencia": ["G"]}).write_parquet(cohort)
    monkeypatch.setattr(recovery, "PLATA_HISTORICO", silver)
    monkeypatch.setattr(recovery, "historical_sources", lambda: [source])
    recovered = tmp_path / "recovered"
    recovery.extract_history(cohort, recovered)
    result = audit.audit_recovery(recovered, cohort, tmp_path / "audit")
    assert result["errors"] == [] and result["panel"]["unique_company_year_all_editions"] == 1
    manifest = json.loads((recovered / "resumen.json").read_text())
    manifest["sources"][0]["output_sha256"] = "0" * 64
    (recovered / "resumen.json").write_text(json.dumps(manifest))
    result = audit.audit_recovery(recovered, cohort, tmp_path / "audit")
    assert any("output_hash" in e for e in result["errors"])


def test_comparison_retains_disagreements_and_checks_duplicate_keys():
    frame = pl.DataFrame({"expediente": [1, 2], "anio": [2025, 2025], "activo": [100, 0]})
    right = frame.rename({"activo": "activos"}).with_columns(pl.lit(100).alias("activos"))
    result = compare_measures(frame, right, {"activo": "activos"})[0]
    assert result["both_reported"] == 2 and result["equal_exact"] == 1
    assert (
        compare_measures(pl.concat([frame, frame]), right, {"activo": "activos"})[0]["status"]
        == "duplicate_keys_requires_review"
    )


def test_legacy_matrix_size_omission_is_supplemented_without_reextraction(tmp_path, monkeypatch):
    import pyarrow.parquet as pq

    silver = tmp_path / "silver"
    source = silver / "scvs/rankings/2012/ranking.parquet"
    write_parquet(
        pl.DataFrame({"expediente": [1], "anio": [2012], "tamano_derivado": ["grande"]}), source, {}
    )
    cohort = tmp_path / "cohort.parquet"
    pl.DataFrame({"expediente": [1], "categoria_referencia": ["G"]}).write_parquet(cohort)
    monkeypatch.setattr(recovery, "PLATA_HISTORICO", silver)
    monkeypatch.setattr(recovery, "historical_sources", lambda: [source])
    recovered = tmp_path / "recovered"
    manifest = recovery.extract_history(cohort, recovered)
    matrix_path = manifest["sources"][0]["coverage"]
    provenance = json.loads(pq.read_metadata(matrix_path).metadata[b"observatorio.provenance"])
    write_parquet(
        pl.read_parquet(matrix_path).drop("tamano_derivado"),
        Path(matrix_path),
        provenance,
    )
    dictionary_path = recovered / "cobertura/diccionario.parquet"
    dictionary = pl.read_parquet(dictionary_path).filter(pl.col("variable") != "tamano_derivado")
    write_parquet(dictionary, dictionary_path, {})
    manifest["sources"][0]["variables"] -= 1
    (recovered / "resumen.json").write_text(json.dumps(manifest))
    result = audit.audit_recovery(recovered, cohort, tmp_path / "audit")
    assert result["errors"] == [] and len(result["warnings"]) == 1
    supplement = pl.read_parquet(result["sources"][0]["coverage_supplement"])
    assert supplement["tamano_derivado"][0] == 2
    assert "tamano_derivado" not in pl.read_parquet_schema(matrix_path)
