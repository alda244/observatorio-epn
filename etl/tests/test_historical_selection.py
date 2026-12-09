from decimal import Decimal

import polars as pl
import pytest

from etl.pipeline.historical.selection import classify, reconcile


def test_selection_original_scope_and_exact_sales_boundary():
    frame = pl.DataFrame(
        {
            "expediente": list(range(1, 12)),
            "ciiu": [
                "J6101",
                "J6201",
                "J6301",
                "J5820",
                "J5811",
                "G1",
                "C1",
                "M1",
                "K642",
                None,
                " g1 ",
            ],
            "ventas": [
                None,
                0,
                -1,
                1,
                2000000,
                1000000,
                1000001,
                5000000,
                6000000,
                2000000,
                1000001,
            ],
        }
    )
    result = classify(frame)
    assert result.filter(pl.col("seleccionada"))["expediente"].to_list() == [
        1,
        2,
        3,
        4,
        7,
        8,
        9,
        11,
    ]
    assert (
        result.filter(pl.col("expediente") == 6)["motivo_seleccion"][0] == "ventas_hasta_un_millon"
    )
    assert result["ciiu"][10] == " g1 "


def test_decimal_and_missing_sales_are_not_eligible_non_tec():
    result = classify(
        pl.DataFrame(
            {
                "expediente": [1, 2],
                "ciiu": ["G1", "G1"],
                "ventas": [Decimal("1000000.000001"), None],
            }
        )
    )
    assert result["seleccionada"].to_list() == [True, False]
    assert result["motivo_seleccion"][1] == "ventas_faltantes"


def test_reconciliation_preserves_exits_reclassification_and_exclusions():
    current = classify(
        pl.DataFrame(
            {
                "expediente": [1, 2, 3, 4, 6],
                "ciiu": ["C1", "G1", "J6101", "A1", "A1"],
                "ventas": [2000000, 0, 0, 2000000, 0],
            }
        )
    )
    previous = pl.DataFrame(
        {"expediente": [1, 2, 5], "grupo": ["G", "G", "TEC"], "ciiu": ["G1", "G1", "J6201"]}
    )
    result = reconcile(current, previous)
    assert result["resultado"].to_list() == [
        "reclasificada",
        "baja",
        "alta",
        "excluida",
        "baja",
        "excluida",
    ]
    assert (
        result.filter(pl.col("expediente") == 5)["motivo_seleccion"][0] == "ausente_ranking_vigente"
    )


def test_conflicting_identity_must_not_choose_arbitrary_row():
    with pytest.raises(ValueError, match="único"):
        classify(pl.DataFrame({"expediente": [1, 1], "ciiu": ["G1", "C1"], "ventas": [0, 0]}))


def test_extract_history_keeps_source_values_years_and_historical_ciiu(tmp_path, monkeypatch):
    from etl.pipeline.historical import recovery as selection
    from etl.pipeline.historical.shared import write_parquet

    silver = tmp_path / "silver"
    source = silver / "scvs/atributos/bi_ranking.parquet"
    frame = pl.DataFrame(
        {
            "expediente": [1, 1, 2],
            "anio": [2011, 2012, 2012],
            "ciiu": ["C1", "G1", "M1"],
            "ventas": [Decimal("0"), None, Decimal("99")],
        }
    )
    write_parquet(frame, source, {"edition": "fixture"})
    cohort = tmp_path / "cohort.parquet"
    pl.DataFrame({"expediente": [1], "categoria_referencia": ["TEC"]}).write_parquet(cohort)
    monkeypatch.setattr(selection, "PLATA_HISTORICO", silver)
    monkeypatch.setattr(selection, "historical_sources", lambda: [source])
    result = selection.extract_history(cohort, tmp_path / "output")
    assert result["sources"][0]["rows"] == 1
    actual = pl.read_parquet(tmp_path / "output/scvs/atributos/bi_ranking.parquet")
    assert actual["ciiu"].to_list() == ["G1"]
    assert actual["categoria_referencia"].to_list() == ["TEC"]
    assert actual["categoria_historica"].to_list() == ["G"]
    assert actual["ventas"].to_list() == [None]
    with pytest.raises(ValueError, match="fuera"):
        selection.extract_history(cohort, silver / "overwritten")


def test_audit_each_delta_checks_bronze_tokens_and_preserves_previous_edition():
    from etl.pipeline.historical.selection import audit_changes

    old = pl.DataFrame(
        {"expediente": [1], "ciiu": ["G1"], "grupo": ["G"], "ventas": [Decimal("2000000")]}
    )
    current = classify(
        pl.DataFrame(
            {
                "expediente": [1, 2],
                "ciiu": ["C1", "J6201"],
                "ventas": [Decimal("2000001"), Decimal(0)],
            }
        )
    )
    raw = pl.DataFrame(
        {
            "expediente": [1, 2],
            "source_record": [4, 7],
            "ciiu_n6": ["C1", "J6201"],
            "ingresos_ventas": ["2000001.00", "0.00"],
        }
    )
    prior = raw.filter(pl.col("expediente") == 1).with_columns(pl.lit("G1").alias("ciiu_n6"))
    comparison = reconcile(current, old)
    audited = audit_changes(comparison, old, old, current, raw, prior)
    assert audited["validada_con_bronze"].to_list() == [True, True]
    assert audited["en_edicion_bi_anterior"].to_list() == [True, False]
    assert audited["ventas_bronze_original"].to_list() == ["2000001.00", "0.00"]
    corrupted = raw.with_columns(pl.lit("999").alias("ingresos_ventas"))
    assert not audit_changes(comparison, old, old, current, corrupted, prior)[
        "validada_con_bronze"
    ].any()


def test_nonpositive_identifiers_do_not_link_companies():
    with pytest.raises(ValueError):
        classify(pl.DataFrame({"expediente": [0], "ciiu": ["G1"], "ventas": [2000000]}))
