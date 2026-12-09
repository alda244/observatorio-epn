import json
from decimal import Decimal
from pathlib import Path

import polars as pl
import pytest

from etl.common import sha256_archivo
from etl.pipeline.historical import audit, gold, recovery
from etl.pipeline.historical import financial_statements as fs
from etl.pipeline.historical.consolidation import plan_consolidation
from etl.pipeline.historical.shared import write_parquet


@pytest.fixture
def gold_inputs(tmp_path, monkeypatch):
    silver, bronze = tmp_path / "silver", tmp_path / "bronze"
    sources = []
    catalogs = {}
    for year in (2012, 2013):
        folder = bronze / f"scvs/estados_financieros/{year}"
        folder.mkdir(parents=True)
        catalog = folder / f"catalogo_{year}_1_2026-12-05.txt"
        catalog.write_text(
            "1\tACTIVO\n2\tPASIVO\n3\tPATRIMONIO NETO\n"
            "101\tACTIVO CORRIENTE\n201\tPASIVO CORRIENTE\n10103\tINVENTARIOS\n999\tOTRA CUENTA\n"
        )
        catalogs[year] = fs.Edition(year, "2026-12-05", (), (catalog,))
        frame = pl.DataFrame(
            {
                "expediente": [1, 2],
                "anio": [year, year],
                "ramo": ["1", "1"],
                "ciiu": ["J6201", "G1"],
                "balance_descuadrado": [False, False],
                "activo": [Decimal(100), Decimal(100)],
                "raw_cuenta_1": ["100.00", "100.00"],
                "raw_cuenta_2": ["50.00", "50.00"],
                "raw_cuenta_3": ["50.00", "50.00"],
                "raw_cuenta_101": ["40.00", "40.00"],
                "raw_cuenta_201": ["20.00", "20.00"],
                "raw_cuenta_10103": ["10.00", "10.00"],
                "cuenta_999": [Decimal("123.456"), Decimal("456.789")],
            }
        )
        source = silver / f"scvs/estados_financieros/{year}/financieros.parquet"
        write_parquet(frame, source, {"edicion": "2026-12-05"})
        sources.append(source)
    bi = bronze / "scvs/atributos/2025/bi_ranking_2026-12-05.csv"
    bi.parent.mkdir(parents=True)
    bi.write_text(
        "anio,expediente,ingresos_ventas,activos,patrimonio,utilidad_neta,utilidad_an_imp,impuesto_renta,costos_ventas_prod,n_empleados,roe\n"
        + "".join(
            f"{year},{exp},80.00,100.00,50.00,8.00,10.00,2.00,40.00,4.00,0.16\n"
            for year in (2012, 2013)
            for exp in (1, 2)
        )
    )
    sources.append(bi)
    monkeypatch.setattr(recovery, "PLATA_HISTORICO", silver)
    monkeypatch.setattr(recovery.config, "CRUDO", bronze)
    monkeypatch.setattr(recovery, "historical_sources", lambda: sources)
    monkeypatch.setattr(fs, "_canonical_edition", lambda year: (catalogs[year], ()))
    cohort = tmp_path / "cohort/empresas.parquet"
    cohort.parent.mkdir()
    pl.DataFrame({"expediente": [1, 2], "categoria_referencia": ["TEC", "G"]}).write_parquet(cohort)
    recovered = tmp_path / "recovered"
    recovery.extract_history(cohort, recovered)
    audited = tmp_path / "audited"
    result = audit.audit_recovery(recovered, cohort, audited)
    assert not result["errors"]
    proposal = tmp_path / "approved/propuesta.json"
    proposal.parent.mkdir()
    analysis = tmp_path / "analysis"
    analysis.mkdir()
    (analysis / "resumen.json").write_text(
        json.dumps({"provenance": {"manifest_sha256": sha256_archivo(recovered / "resumen.json")}})
    )
    plan_consolidation(recovered, audited, analysis, proposal)
    return recovered, cohort, audited, proposal, tmp_path / "gold"


def test_gold_end_to_end_employment_indicators_lineage_and_reuse(gold_inputs):
    plan = gold.plan_gold(*gold_inputs, include_context=False)
    assert plan["status"] == "plan_only" and not Path(plan["destination"]).exists()
    first = gold.materialize_gold(plan)
    assert first["reused"] is False
    release = Path(plan["destination"]) / first["release"]
    manifest = gold.verify_release(release)
    assert manifest["cohort_rows"] == 2 and manifest["observed_company_years"] == 4
    assert manifest["observations_preserved"] == 8
    measures = pl.read_parquet(release / "medida_conciliada/2013.parquet")
    jobs = measures.filter(pl.col("concept") == "empleados")
    assert jobs["value_exact"].to_list() == ["4.00", "4.00"]
    assert jobs["ratio_eligible"].all()
    indicators = pl.read_parquet(release / "indicador/2013.parquet")
    assert indicators.height == 40
    assert indicators.filter(pl.col("indicator") == "ventas_por_empleado")["value"].to_list() == [
        Decimal(20),
        Decimal(20),
    ]
    assert indicators.filter(pl.col("indicator") == "margen_bruto")["value"].to_list() == [
        Decimal(".5"),
        Decimal(".5"),
    ]
    assert indicators.filter(pl.col("indicator") == "remuneracion_media")["status"].to_list() == [
        "unavailable",
        "unavailable",
    ]
    assert pl.read_parquet(release / "ratio_oficial/2013.parquet").height == 58
    assert (
        pl.read_parquet(release / "indicador_categoria/2013.parquet")["value"].to_list()
        == [Decimal(1)] * 6
    )
    queried = gold.lazy_accounts(
        Path(plan["destination"]),
        "scvs/estados_financieros/2013/financieros.parquet",
        ["cuenta_999"],
    ).collect()
    assert queried["cuenta_999"].to_list() == [Decimal("123.456"), Decimal("456.789")]
    second = gold.materialize_gold(plan)
    assert second["reused"] is True and second["release"] == first["release"]
    assert len(list((Path(plan["destination"]) / "releases").iterdir())) == 1


def test_failed_replacement_preserves_previous_gold_pointer(gold_inputs, monkeypatch):
    plan = gold.plan_gold(*gold_inputs, include_context=False)
    gold.materialize_gold(plan)
    pointer = (Path(plan["destination"]) / "current.json").read_bytes()
    proposal = Path(plan["proposal"])
    data = json.loads(proposal.read_text())
    data["comment"] = "different snapshot"
    proposal.write_text(json.dumps(data))
    updated = gold.plan_gold(*gold_inputs, include_context=False)

    def fail(*_):
        raise RuntimeError("injected failure")

    monkeypatch.setattr(gold, "_build", fail)
    with pytest.raises(RuntimeError, match="injected"):
        gold.materialize_gold(updated)
    assert (Path(plan["destination"]) / "current.json").read_bytes() == pointer
    assert not (Path(plan["destination"]) / ".writer.lock").exists()
    assert list((Path(plan["destination"]) / ".staging").glob("*/failure.json"))


def test_input_hash_change_blocks_generation(gold_inputs):
    plan = gold.plan_gold(*gold_inputs, include_context=False)
    proposal = Path(plan["proposal"])
    proposal.write_text(proposal.read_text() + " ")
    with pytest.raises(ValueError, match="Hash"):
        gold.materialize_gold(plan)
    assert not (Path(plan["destination"]) / "current.json").exists()


def test_archived_key_absent_from_latest_panel_is_not_resurrected(tmp_path):
    import pyarrow.parquet as pq

    from etl.pipeline.historical.gold_io import RowsWriter
    from etl.pipeline.historical.gold_measures import MEASURE, reconcile_partition, source_adapter

    items = []
    for day, exp in [("2026-11-11", 2), ("2026-12-05", 1)]:
        path = tmp_path / f"bi_{day}.parquet"
        frame = pl.DataFrame(
            {
                "expediente": [exp],
                "anio": [2012],
                "source_record": [2],
                "source_edition": [day],
                "n_empleados": ["9.00"],
            }
        )
        write_parquet(frame, path, {"edition": day})
        items.append(
            {
                "source_id": f"bronze/scvs/atributos/2025/bi_ranking_{day}.csv",
                "output": str(path),
                "source_sha256": sha256_archivo(path),
            }
        )
    active = gold.active_editions(items)
    assert items[0]["source_id"] not in active and items[1]["source_id"] in active
    path = tmp_path / "candidates.parquet"
    with RowsWriter(path, MEASURE, {}) as writer:
        for _, rows, _ in source_adapter(items[0], 2012, False):
            for row in rows:
                writer.append(row)
    target = tmp_path / "reconciled.parquet"
    reconcile_partition(path, target, {})
    job = pl.read_parquet(target).filter(pl.col("concept") == "empleados")
    assert job["value_exact"][0] is None and job["status"][0] == "missing_or_ineligible"
    assert pq.read_metadata(path).num_rows > 0  # original candidates retained


def test_current_verifier_detects_output_corruption(gold_inputs):
    plan = gold.plan_gold(*gold_inputs, include_context=False)
    result = gold.materialize_gold(plan)
    destination = Path(plan["destination"])
    assert gold.verify_current(destination)["status"] == "validated_local_gold"
    path = destination / result["release"] / "empresa.parquet"
    with path.open("ab") as stream:
        stream.write(b"corruption")
    with pytest.raises(ValueError, match="Integridad"):
        gold.verify_current(destination)


@pytest.mark.parametrize("bad", ["raw_expediente", "raw_anio", "source_edition"])
def test_original_employment_requires_matching_identity_year_and_edition(tmp_path, bad):
    from etl.pipeline.historical.gold_measures import source_adapter

    row = {
        "expediente": [2],
        "anio": [2012],
        "source_record": [2],
        "raw_expediente": ["2"],
        "raw_anio": ["2012"],
        "source_edition": ["2026-12-05"],
        "n_empleados": ["9.00"],
    }
    row[bad] = ["2026-11-11" if bad == "source_edition" else "9999"]
    path = tmp_path / "recovered.parquet"
    write_parquet(pl.DataFrame(row), path, {"edition": "2026-12-05"})
    item = {
        "source_id": "bronze/scvs/atributos/2025/bi_ranking_2026-12-05.csv",
        "output": str(path),
        "source_sha256": sha256_archivo(path),
    }
    with pytest.raises(ValueError):
        list(source_adapter(item, 2012))


@pytest.mark.parametrize(
    "label,expected",
    [
        ("22-oct-2026", "2026-10-22"),
        ("2026-12-05", "2026-12-05"),
        ("sin_fecha", None),
        ("31-feb-2026", None),
    ],
)
def test_publication_dates_never_use_unverified_label_order(label, expected):
    from etl.pipeline.historical.gold_measures import edition_date

    assert edition_date(label) == expected


@pytest.mark.parametrize(
    "sales,expected", [(["25", "75"], Decimal(".625")), (["0", "0"], None), (["-10", "10"], None)]
)
def test_hhi_cohort_denominators_and_null_aggregates(tmp_path, sales, expected):
    from etl.pipeline.historical.gold_aggregates import materialize_aggregates

    stage = tmp_path / "stage"
    rows = pl.DataFrame(
        {
            "expediente": [1, 2, 1, 2],
            "anio": [2012] * 4,
            "concept": ["ventas", "ventas", "gasto_personal", "gasto_personal"],
            "scope": [
                "sales_revenue",
                "sales_revenue",
                "verified_personnel_total",
                "verified_personnel_total",
            ],
            "unit": ["USD_nominal"] * 4,
            "value_exact": [*sales, None, None],
            "ratio_eligible": [True, True, False, False],
        }
    )
    write_parquet(rows, stage / "medida_conciliada/2012.parquet", {})
    cohort = pl.DataFrame({"expediente": [1, 2, 3], "categoria_referencia": ["G"] * 3})
    observed = pl.DataFrame({"expediente": [1, 2], "anio": [2012, 2012]})
    common_variable = rows.filter(pl.col("concept") == "ventas").select(
        "expediente", "concept", "scope", "unit"
    )
    materialize_aggregates(
        stage, [2012], cohort, observed, {1, 2}, common_variable, {"rule_version": "fixture"}
    )
    hhi = pl.read_parquet(stage / "indicador_categoria/2012.parquet")
    assert hhi["value"].to_list() == [expected] * 3
    assert all("not_national" in value for value in hhi["population"])
    totals = pl.read_parquet(stage / "agregado_cohorte/2012.parquet")
    assert (
        totals.filter(pl.col("concept") == "gasto_personal")["sum_reported_exact"].null_count() == 3
    )
    available = totals.filter((pl.col("concept") == "ventas") & (pl.col("panel") == "disponible"))
    assert available["cohort_companies"][0] == 3 and available["eligible_values"][0] == 2
    assert available["coverage_observed"][0] == 1
