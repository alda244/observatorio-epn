from decimal import Decimal

import polars as pl
import pyarrow.parquet as pq
import pytest

from etl.pipeline.historical import recovery as rec
from etl.pipeline.historical.shared import write_parquet


def test_coverage_distinguishes_zero_missing_invalid_and_derived_without_changing_values():
    frame = pl.DataFrame(
        {
            "expediente": [1, 2, 3, 4],
            "anio": [2025] * 4,
            "ventas": [Decimal(0), None, Decimal(7), None],
            "raw_ventas": ["0", "", "7", "bad"],
            "activo": [Decimal(0), Decimal(3), None, Decimal(9)],
            "activo_derivado": [True, True, False, False],
            "balance_descuadrado": [False, False, False, True],
            "ingresos_ventas": ["0.00", "", None, "bad"],
        }
    )
    actual, dictionary = rec.coverage_matrix(frame, {"id": "bi", "edition": "fixture"})
    assert actual["ventas"].to_list() == [1, 0, 2, 6]
    assert actual["activo"].to_list() == [3, 4, 0, 2]
    assert actual["ingresos_ventas"].to_list() == [1, 0, 0, 6]
    assert actual["balance_descuadrado"].to_list() == [False, False, False, True]
    assert frame["ventas"].to_list() == [Decimal(0), None, Decimal(7), None]
    assert "raw_ventas" not in actual.columns
    assert next(d for d in dictionary if d["variable"] == "ventas")["raw_variable"] == "raw_ventas"


def test_ambiguous_and_no_catalog_are_not_ordinary_missing():
    frame = pl.DataFrame(
        {
            "expediente": [1, 2],
            "ramo": ["1", "2"],
            "capital": [None, None],
            "activo": [Decimal(1), Decimal(2)],
            "activo_derivado": [True, False],
        }
    )
    context = {
        "id": "scvs/estados_financieros/2025/financieros.parquet",
        "edition": "x",
        "quality": {
            "calidad": {
                "homologacion": {
                    "conceptos_sin_codigo_por_ramo": {"1": ["capital", "activo"], "2": ["capital"]},
                    "conceptos_ambiguos_sin_jerarquia_por_ramo": {"1": {"capital": ["9", "8"]}},
                }
            }
        },
    }
    result, _ = rec.coverage_matrix(frame, context)
    assert result["capital"].to_list() == [5, 7]
    assert result["activo"].to_list() == [4, 2]


def test_panel_year_is_not_the_folder_reference_year_and_absence_is_explicit():
    keys = pl.DataFrame({"expediente": [1, 2], "categoria_referencia": ["TEC", "G"]})
    frame = pl.DataFrame({"expediente": [1, 1], "anio": [2012, 2012]})
    context = {"id": "bronze/scvs/atributos/2025/bi_ranking_2026-12-05.csv", "edition": "x"}
    result = rec.observation_grid(frame, keys, context)
    assert result.height == 28
    assert (
        result.filter((pl.col("expediente") == 1) & (pl.col("anio") == 2012))["observaciones"][0]
        == 2
    )
    assert result.filter(pl.col("expediente") == 2)["observaciones"].sum() == 0
    snapshot = rec.observation_grid(frame.drop("anio"), keys, context)
    assert snapshot.height == 2 and snapshot["anio"].null_count() == 2


def test_latin1_previous_edition_is_streamed_and_original_accounts_retained(tmp_path):
    path = tmp_path / "balances_2015_3_2026-11-11.txt"
    header = "AÑO\tEXPEDIENTE\tRUC\tNOMBRE\tRAMA\tDESCRIPCION\tCIIU\tCUENTA_601\n"
    body = "2015\t1\t1790000000001\tCOMPAÑÍA\tG\tComercio\tG1\t123,4500\n"
    body += "2015\t2\t1790000000002\tOTRA\tG\tComercio\tG1\t0\n"
    path.write_bytes((header + body).encode("latin-1"))
    result = rec.read_selected(path, pl.DataFrame({"expediente": [1]}))
    assert result.height == 1
    assert result["nombre"][0] == "COMPAÑÍA"
    assert result["CUENTA_601"][0] == "123,4500"
    assert result["source_record"][0] == 2
    assert result["ramo"][0] == "3"


def test_original_bi_tokens_and_distinct_editions_are_not_overwritten(tmp_path):
    for edition, value in [("old", "9.00"), ("new", "10.00")]:
        path = tmp_path / f"bi_ranking_{edition}.csv"
        path.write_text("anio,expediente,n_empleados,ingresos_ventas\n2012,1," + value + ",0.00\n")
        selected = rec.read_selected(path, pl.DataFrame({"expediente": [1]}))
        assert selected["n_empleados"][0] == value
        assert selected["ingresos_ventas"][0] == "0.00"
        assert selected["raw_anio"][0] == "2012"


def test_extraction_keeps_conflicts_duplicate_observations_and_empty_members(tmp_path, monkeypatch):
    silver = tmp_path / "silver"
    source = silver / "scvs/rankings/2012/ranking.parquet"
    write_parquet(
        pl.DataFrame(
            {
                "expediente": [1, 1, 3],
                "anio": [2012] * 3,
                "ruc": ["111", "222", "333"],
                "ciiu": ["G1"] * 3,
                "ventas": [0, None, 99],
            }
        ),
        source,
        {"edition": "fixture"},
    )
    keys = tmp_path / "cohort.parquet"
    pl.DataFrame(
        {
            "expediente": [1, 2],
            "categoria_referencia": ["TEC", "C"],
            "ruc_referencia": ["111", "444"],
        }
    ).write_parquet(keys)
    monkeypatch.setattr(rec, "PLATA_HISTORICO", silver)
    monkeypatch.setattr(rec, "historical_sources", lambda: [source])
    result = rec.extract_history(keys, tmp_path / "output")
    assert result["sources"][0]["rows"] == 2
    assert result["sources"][0]["ruc_conflicts"] == 1
    assert result["missing_observations"] == 1
    assert pq.read_metadata(result["sources"][0]["coverage"]).num_rows == 2
    repeated = rec.extract_history(keys, tmp_path / "output")
    assert repeated["sources"][0]["output_sha256"] == result["sources"][0]["output_sha256"]
    assert result["status"] == "extracted_sources_with_coverage_not_gold"
    # Catalog/code semantics remain outside any unverified equation-based correction.
    values = pl.read_parquet(result["sources"][0]["output"])["ventas"].to_list()
    assert values == [0, None]


def test_missing_inputs_fail_before_success_marker_and_plan_does_not_write(tmp_path, monkeypatch):
    keys = tmp_path / "cohort.parquet"
    pl.DataFrame({"expediente": [1], "categoria_referencia": ["TEC"]}).write_parquet(keys)
    monkeypatch.setattr(rec, "historical_sources", lambda: [tmp_path / "missing.parquet"])
    with pytest.raises(FileNotFoundError):
        rec.extract_history(keys, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_raw_coverage_does_not_round_tiny_nonzero_amounts_to_zero():
    frame = pl.DataFrame(
        {
            "expediente": [1, 2, 3, 4],
            "ingresos_ventas": ["0.00000001", "-0,00000001", "0.00e5", "bad"],
        }
    )
    matrix, _ = rec.coverage_matrix(frame, {"id": "raw", "edition": "x"})
    assert matrix["ingresos_ventas"].to_list() == [2, 2, 1, 6]


def test_csv_locator_precedes_fiscal_and_cohort_filtering(tmp_path):
    path = tmp_path / "bi_ranking_x.csv"
    path.write_text("anio,expediente,ingresos_ventas\n2008,1,77\n2012,9,88\n2012,1,0.00\n")
    selected = rec.read_selected(path, pl.DataFrame({"expediente": [1]}))
    assert selected["source_record"].to_list() == [4]
    assert selected["ingresos_ventas"].to_list() == ["0.00"]


def test_financial_extraction_writes_account_and_alias_lineage(tmp_path, monkeypatch):
    silver = tmp_path / "silver"
    source = silver / "scvs/estados_financieros/2012/financieros.parquet"
    catalog = tmp_path / "catalogo_2012_1.txt"
    catalog.write_text("1\tACTIVO\n101\tACTIVO CORRIENTE\n102\tACTIVO NO CORRIENTE\n")
    frame = pl.DataFrame(
        {
            "expediente": [1],
            "anio": [2012],
            "ramo": ["1"],
            "activo": [Decimal("12.00")],
            "cuenta_1": [Decimal("12.00")],
            "raw_cuenta_1": ["12,00"],
            "balance_descuadrado": [True],
        }
    )
    write_parquet(frame, source, {"anio": 2012})
    cohort = tmp_path / "cohort.parquet"
    pl.DataFrame({"expediente": [1], "categoria_referencia": ["TEC"]}).write_parquet(cohort)
    edition = rec.fs.Edition(2012, None, (), (catalog,))
    monkeypatch.setattr(rec, "PLATA_HISTORICO", silver)
    monkeypatch.setattr(rec, "historical_sources", lambda: [source])
    monkeypatch.setattr(rec.fs, "_canonical_edition", lambda year: (edition, ()))
    rec.extract_history(cohort, tmp_path / "output")
    aliases = pl.read_parquet(tmp_path / "output/cobertura/homologacion.parquet")
    assert aliases.filter(pl.col("concepto") == "activo")["codigo"].to_list() == ["1"]
    values = pl.read_parquet(tmp_path / "output/scvs/estados_financieros/2012/financieros.parquet")
    assert values["raw_cuenta_1"][0] == "12,00"
    matrix_path = (
        tmp_path / "output/cobertura/variables/scvs/estados_financieros/2012/financieros.parquet"
    )
    matrix = pl.read_parquet(matrix_path)
    assert matrix["balance_descuadrado"][0] is True
    assert matrix["cuenta_1"][0] == 2


def test_derived_size_is_a_variable_not_a_boolean_derivation_flag():
    frame = pl.DataFrame(
        {
            "expediente": [1],
            "tamano_derivado": ["grande"],
            "activo": [Decimal(10)],
            "activo_derivado": [True],
        }
    )
    matrix, dictionary = rec.coverage_matrix(frame, {"id": "ranking", "edition": "fixture"})
    assert matrix["tamano_derivado"][0] == 2
    assert matrix["activo"][0] == 4
    assert "activo_derivado" not in [v["variable"] for v in dictionary]
