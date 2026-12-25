from datetime import date

from etl.procesamiento import source_watch as watch


def test_scan_detects_new_modified_and_deleted_files_and_reuses_unchanged_hashes(
    tmp_path, monkeypatch
):
    (tmp_path / "sri").mkdir()
    (tmp_path / "sri" / "a.csv").write_text("1")
    (tmp_path / "sri" / "b.csv").write_text("2")
    first, changes = watch.scan_files(tmp_path, {})
    assert sorted(changes["nuevos"]) == ["sri/a.csv", "sri/b.csv"]
    calls = []
    original = watch._sha256
    monkeypatch.setattr(watch, "_sha256", lambda p: calls.append(p.name) or original(p))
    (tmp_path / "sri" / "b.csv").write_text("22")
    (tmp_path / "sri" / "a.csv").unlink()
    (tmp_path / "sri" / "c.csv").write_text("3")
    second, changes = watch.scan_files(tmp_path, first)
    assert changes == {"nuevos": ["sri/c.csv"], "modificados": ["sri/b.csv"],
                       "eliminados": ["sri/a.csv"]}  # fmt: skip
    assert sorted(calls) == ["b.csv", "c.csv"]  # solo se recalculan los archivos cambiados


def test_integrity_respects_documented_removals_and_flags_mismatches():
    state = {"scvs/x.zip": {"sha256": "aa"}, "scvs/y.zip": {"sha256": "bb"}}
    manifest = [
        {"archivo": "scvs/x.zip", "sha256": "aa", "nota": ""},
        {"archivo": "scvs/y.zip", "sha256": "zz", "nota": ""},
        {"archivo": "inec/z.csv", "sha256": "cc", "nota": "extraído; eliminado el 2026-12-21"},
        {"archivo": "inec/w.csv", "sha256": "dd", "nota": ""},
    ]
    assert watch.manifest_integrity(manifest, state) == [
        {"archivo": "scvs/y.zip", "problema": "sha256_distinto"},
        {"archivo": "inec/w.csv", "problema": "falta"},
    ]


def test_freshness_uses_each_source_frequency_with_margin():
    manifest = [
        {"archivo": "scvs/r.xlsx", "fecha_descarga": "2026-11-01"},
        {"archivo": "inec/t.zip", "fecha_descarga": "2026-03-01"},
    ]
    result = watch.freshness({}, manifest, date(2026, 12, 25))
    assert result["scvs"]["estado"] == "desactualizada"  # 54 días > 31 × 1,2
    assert result["inec"]["estado"] == "vigente"  # 299 días < 366 × 1,2
    assert result["bce"]["estado"] == "sin_datos"


def test_quality_alerts_on_drops_and_inconsistencies_only():
    before = {"sitios_verificados": 1271, "empresas_cohorte": 14080}
    assert (
        watch.quality_alerts({"sitios_verificados": 1260, "empresas_cohorte": 14080}, before) == []
    )
    alerts = watch.quality_alerts(
        {"sitios_verificados": 1100, "empresas_cohorte": 14080, "diferencias_csv_base": 2}, before
    )
    assert {a["indicador"] for a in alerts} == {"sitios_verificados", "diferencias_csv_base"}
