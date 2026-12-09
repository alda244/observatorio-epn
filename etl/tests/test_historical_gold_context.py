from decimal import Decimal
from types import SimpleNamespace

import polars as pl
import pytest

from etl.pipeline.historical import gold_context


def test_reem_population_counts_zero_and_null_stay_independent():
    frame = pl.DataFrame(
        {
            "id_empresa": ["anonymous_a", "anonymous_b"],
            "anio": [2025, 2025],
            "codigo_seccion": ["C", "C"],
            "codigo_provincia": ["17", "17"],
            "ventas_totales": [Decimal(0), None],
        }
    )
    result = gold_context.aggregate_reem(
        frame.lazy(), {"ventas_totales": {"unit": "USD_nominal"}}, "national_enterprises"
    )
    amount = result.filter(
        (pl.col("aggregation_level") == "national") & (pl.col("variable") == "ventas_totales")
    )
    assert amount["value_repr"][0] == "0"
    assert amount["nonmissing"][0] == 1 and amount["missing"][0] == 1
    assert "expediente" not in result.columns and "id_empresa" not in result.columns
    all_missing = gold_context.aggregate_reem(
        frame.with_columns(pl.lit(None, dtype=pl.Decimal(38, 6)).alias("ventas_totales")).lazy(),
        {"ventas_totales": {"unit": "USD_nominal"}},
        "national_enterprises",
    )
    assert (
        all_missing.filter(pl.col("variable") == "ventas_totales")["value_repr"].null_count() == 2
    )


def test_duplicate_anonymous_entities_block_amount_sums():
    frame = pl.DataFrame({"id_empresa": ["a", "a"], "anio": [2025, 2025]})
    with pytest.raises(ValueError, match="Duplicados"):
        gold_context.aggregate_reem(frame.lazy(), {}, "national_enterprises")


def test_definitions_require_verified_nominal_units(monkeypatch, tmp_path):
    rows = [
        [1, "ventas_totales", "Ventas", "Ventas (dólares corrientes)"],
        [2, "remuneraciones", "Sin unidad verificada"],
        [3, "plazas_equiv", "Plazas de empleo equivalente"],
    ]
    book = SimpleNamespace(
        sheet_names=["Diccionario BDD EMPRESA"],
        get_sheet_by_name=lambda _: SimpleNamespace(to_python=lambda: rows),
    )
    monkeypatch.setattr(gold_context, "CalamineWorkbook", SimpleNamespace(from_path=lambda _: book))
    definitions = gold_context.reem_definitions(tmp_path / "dictionary.xlsx")
    assert definitions["ventas_totales"]["unit"] == "USD_nominal"
    assert "remuneraciones" not in definitions
    assert definitions["plazas_equiv"]["unit"] == "registered_equivalent_jobs"


def test_context_materialization_uses_only_verified_nominal_bce_sheets(tmp_path, monkeypatch):
    from etl.pipeline.historical.shared import write_parquet

    silver = tmp_path / "silver"
    monkeypatch.setattr(gold_context, "PLATA_HISTORICO", silver)
    monkeypatch.setattr(gold_context.config, "CRUDO", tmp_path / "bronze")
    for name in ("empresas_2012_2024", "empresas_2025", "establecimientos_2025"):
        frame = pl.DataFrame(
            {"id_empresa": ["anonymous"], "anio": [2025], "ventas_totales": [Decimal("10.00")]}
        )
        write_parquet(frame, silver / f"inec/reem/{name}.parquet", {})
    tabs = silver / "inec/reem_tabulados"
    write_parquet(
        pl.DataFrame(
            {
                "cuadro": ["a"],
                "categoria": ["Total"],
                "serie": ["Nro"],
                "valor": [1.0],
                "valor_crudo": ["1"],
                "es_porcentaje": [False],
            }
        ),
        tabs / "cuadros.parquet",
        {},
    )
    import json

    (tabs / "resumen.json").write_text(
        json.dumps({"detalle": {"a": {"titulo": "EMPRESAS (Número)"}}})
    )
    write_parquet(
        pl.DataFrame(
            {
                "hoja": ["PIB_Gasto_Corriente", "PIB_Gasto_CM"],
                "Variable": ["PIB", "PIB"],
                "periodo": ["2024 (p)", "2024 (p)"],
                "valor": [Decimal(100), Decimal(90)],
            }
        ),
        silver / "bce/bam_pib_2018_2024p.parquet",
        {},
    )
    rows = [[1, "ventas_totales", "Ventas Totales (dólares corrientes)"]]

    def workbook(path):
        names = ["Diccionario BDD EMPRESA", "Diccionario BDD ESTABLECIMIENTO"]
        return SimpleNamespace(
            sheet_names=names,
            get_sheet_by_name=lambda sheet: SimpleNamespace(
                to_python=lambda: [["Millones de USD"]] if sheet.startswith("PIB") else rows
            ),
        )

    monkeypatch.setattr(gold_context, "CalamineWorkbook", SimpleNamespace(from_path=workbook))
    stage = tmp_path / "stage"
    report = gold_context.materialize_context(stage, {})
    bce = pl.read_parquet(stage / "bce_serie/pib_nominal.parquet")
    assert bce.height == 1 and bce["unit"][0] == "million_USD_nominal"
    assert bce["price_basis"][0] == "current_prices" and bce["statistical_eligible"][0]
    assert report["identity_join_with_scvs"] is False
    assert report["real_company_amounts_generated"] is False
    assert any(x.get("sheet") == "PIB_Gasto_CM" for x in report["deferred_context"])


def test_equivalent_jobs_are_fractional_and_deterministically_decimalized():
    frame = pl.DataFrame(
        {"id_empresa": ["a", "b"], "anio": [2025, 2025], "plazas_equiv": [0.0833333333333333, 1.0]}
    )
    definitions = {"plazas_equiv": {"unit": "registered_equivalent_jobs"}}
    rows = gold_context.aggregate_reem(frame.lazy(), definitions, "national_enterprises")
    value = rows.filter(pl.col("variable") == "plazas_equiv")["value_repr"][0]
    assert Decimal(value) == Decimal("1.083333333333333300")
    assert "Float64" not in str(rows["precision_basis"].to_list())
