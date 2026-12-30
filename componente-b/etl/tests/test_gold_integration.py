"""Offline preparation: no PostgreSQL, migrations, COPY or real dataset writes."""

from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from etl.common import sha256_archivo
from etl.procesamiento.gold import materialize_gold, plan_gold
from etl.publicacion.gold import checked_path, iter_artifact_batches, validate_schema
from etl.publicacion.gold_audit import audit_semantics
from etl.publicacion.gold_schema import CONTRACT, metadata, tables

pytest_plugins = ["test_historical_gold"]


def test_all_relational_tables_compile_and_frozen_migration_matches():
    ddl = (Path(__file__).parents[1] / "migrations/sql/0016_local_gold.sql").read_text()
    # Frozen 0016 remains unchanged; 0019 moves the same physical relations in place.
    ddl = ddl.replace("gold.", "public.gold_")
    assert len(tables) == 19
    for table in metadata.sorted_tables:
        expected = str(CreateTable(table).compile(dialect=postgresql.dialect())).strip()
        assert expected + ";" in ddl
    assert "rol_api" in ddl and "REVOKE" in ddl
    assert "Only loading to validated transition allowed" in ddl


def test_numeric_units_and_snapshot_keys_are_not_coerced():
    assert str(tables["indicador"].c.value.type) == "NUMERIC(38, 12)"
    assert str(tables["medida_observada"].c.value.type) == "NUMERIC(38, 6)"
    assert tables["observacion_fuente"].c.anio.nullable
    assert not tables["empresa_anio"].c.anio.nullable
    assert "release_key" in tables["medida_observada"].primary_key.columns
    assert "release_id" not in tables["medida_observada"].columns
    assert "artifact_path" not in tables["medida_observada"].columns
    assert CONTRACT["tables"]["reem_estadistica"]["key"] == ["artifact_path", "artifact_row"]


def test_batches_preserve_decimal_null_zero_and_lineage(tmp_path):
    directory = tmp_path / "medida_observada"
    directory.mkdir()
    path = directory / "2012.parquet"
    from etl.procesamiento.gold_measures import MEASURE

    rows = []
    for index, value in enumerate([Decimal("0.000000"), None, Decimal("12.123456")]):
        row = dict.fromkeys(MEASURE.names)
        row.update(
            measure_id=str(index),
            value=value,
            quality_flags=["balance_descuadrado"],
            raw_value="original",
            derivation_fields=[],
        )
        rows.append(row)
    pq.write_table(pa.Table.from_pylist(rows, schema=MEASURE), path)
    item = {"path": "medida_observada/2012.parquet", "sha256": sha256_archivo(path), "rows": 3}
    batches = list(iter_artifact_batches(tmp_path, item, "a" * 64, batch_size=2))
    assert list(map(len, batches)) == [2, 1]
    actual = sum(batches, [])
    assert [r["value"] for r in actual] == [r["value"] for r in rows]
    assert [r["artifact_row"] for r in actual] == [0, 1, 2]
    assert actual[0]["quality_flags"] == ["balance_descuadrado"]
    assert actual[0]["release_id"] == "a" * 64
    item["sha256"] = "b" * 64
    with pytest.raises(ValueError, match="checksum"):
        list(iter_artifact_batches(tmp_path, item, "a" * 64))


def test_paths_and_float_money_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="outside"):
        checked_path(tmp_path, "../escape.parquet")
    from etl.procesamiento.gold_measures import RECONCILED

    schema = pa.schema(
        [(f.name, pa.float64() if f.name == "value" else f.type) for f in RECONCILED]
    )
    path = tmp_path / "bad.parquet"
    pq.write_table(pa.Table.from_pylist([], schema=schema), path)
    with pytest.raises(ValueError, match="Incompatible type"):
        validate_schema(path, "medida_conciliada")


def test_semantic_audit_checks_calculated_operand_identity(gold_inputs):
    plan = plan_gold(*gold_inputs, include_context=False)
    result = materialize_gold(plan)
    destination = gold_inputs[-1]
    report = audit_semantics(destination, result["fingerprint"])
    assert report["status"] == "semantic_lineage_checked_not_loaded"
    assert len(report["indicator_coverage"]) == 40
    assert len(report["official_ratio_rows"]) == 29
    assert report["persistent_sources_verified"] == 3
    with pytest.raises(ValueError, match="baseline"):
        audit_semantics(destination, "f" * 64)


def test_no_new_formula_engine_in_gold_projections():
    from etl.publicacion.vistas import vistas_gold

    vistas = vistas_gold()
    assert set(vistas) == {"gold_" + k for k in CONTRACT["tables"]} | {
        "gold_dataset",
        "gold_release",
    }
    for nombre, consulta in vistas.items():
        code = consulta.lower()
        assert "integration_state = 'validated'" in code
        if nombre == "gold_dataset":
            assert "sum(a.row_count)" in code
        else:
            assert "sum(" not in code and "round(" not in code


def test_count_gate_rejects_partial_database():
    from etl.publicacion.gold_load import validate_counts

    class Connection:
        def scalar(self, statement):
            return 0

    with pytest.raises(ValueError, match="Relational count differs"):
        validate_counts(Connection(), "a" * 64, {"tables": {"empresa": 14080}, "artifacts": 113})


class ProbeEngine:
    @contextmanager
    def begin(self):
        yield self

    def scalar(self, statement):
        return "observatorio_local" if "current_database" in str(statement) else "postgres"

    def execute(self, *args):
        assert "pg_advisory_xact_lock" in str(args[0])


def test_loader_refuses_insufficient_space_before_copy_or_audit(monkeypatch, tmp_path):
    from etl.publicacion import gold_load

    monkeypatch.setattr(
        gold_load,
        "integration_plan",
        lambda *args: {
            "estimated_database_free_bytes": 1000,
        },
    )
    monkeypatch.setattr(gold_load, "reuse_existing", lambda *args: False)
    with pytest.raises(ValueError, match="Provision"):
        gold_load.load_gold(ProbeEngine(), tmp_path, "a" * 64, available_bytes=999)


def test_existing_release_does_not_require_space_for_second_copy(monkeypatch, tmp_path):
    from etl.publicacion import gold_load

    monkeypatch.setattr(
        gold_load,
        "integration_plan",
        lambda *args: {
            "estimated_database_free_bytes": 1000,
        },
    )
    monkeypatch.setattr(gold_load, "reuse_existing", lambda *args: True)
    result = gold_load.load_gold(ProbeEngine(), tmp_path, "a" * 64, available_bytes=0)
    assert result["reused"] is True
