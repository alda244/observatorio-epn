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


def test_structure_signature_reads_csv_and_zip_headers(tmp_path):
    import zipfile

    from etl.procesamiento.source_watch import structure_signature

    (tmp_path / "a.csv").write_text("RUC;Nombre;Estado\n1;x;A\n", encoding="latin-1")
    with zipfile.ZipFile(tmp_path / "b_2024.zip", "w") as archive:
        archive.writestr("datos_2024.csv", "ruc,monto\n1,2\n")
        archive.writestr("leeme.pdf", "x")
    assert structure_signature(tmp_path / "a.csv") == {".": ["ruc", "nombre", "estado"]}
    assert structure_signature(tmp_path / "b_2024.zip") == {"datos_#.csv": ["ruc", "monto"]}
    (tmp_path / "c.json").write_text("{}")
    assert structure_signature(tmp_path / "c.json") is None


def test_structure_changes_compares_with_sibling_year():
    from etl.procesamiento.source_watch import structure_changes

    previous = {"sercop/releases_2025.zip": {"estructura": {"awards.csv": ["id", "monto"]}}}
    state = {
        **previous,
        "sercop/releases_2026.zip": {"estructura": {"awards.csv": ["id", "valor", "moneda"]}},
    }
    [change] = structure_changes(["sercop/releases_2026.zip"], state, previous)
    assert change["referencia"] == "sercop/releases_2025.zip"
    assert change["columnas_nuevas"] == ["valor", "moneda"]
    assert change["columnas_ausentes"] == ["monto"]
    same = {"sercop/releases_2026.zip": {"estructura": {"awards.csv": ["monto", "id"]}}}
    [order] = structure_changes(["sercop/releases_2026.zip"], previous | same, previous)
    assert order["orden_distinto"] and not order["columnas_ausentes"]


def test_processing_plan_routes_scopes_and_blocks_structure_changes():
    from etl.procesamiento.source_watch import processing_plan

    changes = {
        "nuevos": [
            "inec/enesem/tic_2025/tic.zip",
            "reguladores/x.csv",
            "mintel/nmcis/mintel-kpi-nmcis-2026-da.csv",
        ],
        "modificados": [
            "scvs/rankings/ranking_2025.xlsx",
            "sri/SRI_RUC_Napo.zip",
            "sri/ventas/2026/sri_ventas_2026.csv",
            "sri/SRI_MERCADOSENLINEA.csv",
        ],
    }
    plan = processing_plan(
        changes,
        [
            {"archivo": "sri/SRI_RUC_Napo.zip", "columnas_ausentes": ["ruc"]},
            {"archivo": "scvs/rankings/ranking_2025.xlsx", "orden_distinto": True},
        ],
    )
    by_dag = {(p["dag_id"], p.get("conf_sugerida", {}).get("scope")): p for p in plan}
    ranking = by_dag[("observatorio_scvs_silver", "rankings")]
    assert ranking["conf_sugerida"]["validate_only"] is True
    assert ranking["conf_sugerida"]["approved_by"] == ""
    assert any("gold_deployment" in d for d in ranking["dependencias"])
    assert by_dag[("observatorio_inec_context", "tabulations")]["estado"] == "listo_para_validacion"
    registry = by_dag[("observatorio_scvs_silver", None)]
    assert registry["conf_sugerida"]["registry_only"] is True
    assert registry["estado"] == "requiere_revision_de_estructura"
    assert by_dag[(None, None)]["archivos"] == ["reguladores/x.csv"]
    sales = by_dag[("observatorio_bce_context", "sri_sales")]
    assert sales["archivos"] == ["sri/ventas/2026/sri_ventas_2026.csv"]
    assert "validate_only" not in sales["conf_sugerida"]
    digital = by_dag[("observatorio_bce_context", "digital_services")]
    assert digital["archivos"] == ["mintel/nmcis/mintel-kpi-nmcis-2026-da.csv",
                                   "sri/SRI_MERCADOSENLINEA.csv"]  # fmt: skip
    assert registry["archivos"] == ["sri/SRI_RUC_Napo.zip"]  # el catastro no va al registro RUC
