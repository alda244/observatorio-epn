"""Projection contracts: preserve content, row locators and catalog pagination."""

import json
from pathlib import Path

import pytest
from jinja2 import Environment, StrictUndefined

from etl.publicacion.gold_projection import STORAGE, projection_query, validate_projections
from etl.publicacion.gold_schema import CONTENT_CONTRACT


def test_storage_contract_does_not_replace_content_contract():
    assert STORAGE["content_contract"] == "gold_relational_v1.json"
    assert set(STORAGE["derived_relations"]) <= CONTENT_CONTRACT["tables"].keys()
    assert len(CONTENT_CONTRACT["tables"]) - len(STORAGE["derived_relations"]) + 2 == 19
    with pytest.raises(ValueError, match="not a derived"):
        projection_query("indicador")


def test_dbt_catalog_uses_logical_keys_without_postgres_primary_keys():
    path = Path(__file__).parents[2] / "analytics/models/gold/gold_dataset.sql"
    sql = (
        Environment(undefined=StrictUndefined)
        .from_string(path.read_text())
        .render(
            config=lambda **_: "",
            var=lambda *_: CONTENT_CONTRACT,
            source=lambda namespace, name: f"{namespace}.{name}",
        )
    )
    assert "pg_index" not in sql
    assert "'artifact_id'" in sql and "'artifact_path'" not in sql
    assert "'cobertura_empresa_anio'" in sql


class Result:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return self

    def one(self):
        return self.row


class Connection:
    def __init__(self, report, rule="master-v3-approved/local-gold-v1"):
        self.report, self.rule = report, rule

    def scalar(self, *args):
        return self.rule

    def execute(self, statement, parameters):
        assert "EXCEPT ALL" in str(statement)
        assert parameters == {"key": 7}
        return Result(self.report)


def test_equivalence_gate_rejects_missing_extra_and_unknown_rule(monkeypatch):
    monkeypatch.setattr(
        "etl.publicacion.gold_projection.validate_projection_types", lambda *_: None
    )
    for missing, extra in [(1, 0), (0, 1)]:
        with pytest.raises(ValueError, match="projection differs"):
            validate_projections(
                Connection(dict(expected=3, actual=3, missing=missing, extra=extra)), 7
            )
    with pytest.raises(ValueError, match="versioned coverage"):
        validate_projections(Connection({}, "unknown-rule"), 7)
    report = dict(expected=3, actual=3, missing=0, extra=0)
    assert all(r == report for r in validate_projections(Connection(report), 7).values())


def test_period_contract_is_explicit_and_frozen():
    sql = projection_query("cobertura_empresa_anio")
    for rule, (start, end) in STORAGE["periods_by_rule"].items():
        assert f"('{rule}', {start}, {end})" in sql
    # Content remains the original, untouched version, not a storage layout.
    assert json.loads(json.dumps(CONTENT_CONTRACT))["version"] == "1.0.0"


def test_native_type_gate_rejects_column_or_typmod_change(monkeypatch):
    from etl.publicacion import gold_projection

    signatures = iter([[("anio", 21, -1)], [("anio", 23, -1)]])
    monkeypatch.setattr(gold_projection, "_query_signature", lambda *_: next(signatures))
    with pytest.raises(ValueError, match="type/column order"):
        gold_projection.validate_projection_types(None, "cobertura_empresa_anio")


def test_offline_migration_never_targets_airflow_version():
    import subprocess
    import sys

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            "etl/alembic.ini",
            "upgrade",
            "0019_public_layout:0020_gold_projections",
            "--sql",
        ],
        cwd=Path(__file__).parents[2],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "UPDATE public.etl_alembic_version" in result.stdout
    assert "UPDATE public.alembic_version" not in result.stdout
    assert "DROP TABLE" not in result.stdout and "CASCADE" not in result.stdout
