"""Airflow layout contract and connection isolation, without an Airflow host environment."""

import importlib.util
from pathlib import Path

import pytest
import yaml

from etl.bd.airflow_layout_v1 import LAYOUT, quote


def test_reviewed_manifest_and_safe_identifiers():
    assert len(set(LAYOUT["tables"])) == 60
    assert len(set(LAYOUT["sequences"])) == 18
    assert "alembic_version" in LAYOUT["tables"]
    assert "etl_alembic_version" not in LAYOUT["tables"]
    assert quote('a"; DROP TABLE data') == '"a""; DROP TABLE data"'


def test_airflow_both_drivers_use_service_specific_search_path():
    root = Path(__file__).parents[2]
    path = root / "infra/airflow/observatorio_airflow_settings.py"
    spec = importlib.util.spec_from_file_location("observatorio_airflow_settings", path)
    settings = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(settings)
    compose = yaml.safe_load((root / "docker-compose.yml").read_text())
    airflow = compose["services"]["airflow"]["environment"]
    assert airflow["AIRFLOW__DATABASE__SQL_ALCHEMY_SCHEMA"] == settings.METADATA_SCHEMA == "airflow"
    assert f"search_path={settings.SEARCH_PATH}" in settings.SYNC_CONNECT_ARGS["options"]
    assert settings.ASYNC_CONNECT_ARGS["server_settings"]["search_path"] == "airflow,public"
    for service in ("api", "etl", "db"):
        assert (
            "AIRFLOW__DATABASE__SQL_ALCHEMY_CONNECT_ARGS"
            not in compose["services"][service]["environment"]
        )
        assert "PGOPTIONS" not in compose["services"][service]["environment"]


def test_obsolete_cross_database_transfer_is_unavailable():
    from typer.testing import CliRunner

    from etl.cli import app

    help_text = CliRunner().invoke(app, ["--help"]).output
    assert "estado-airflow" in help_text
    assert "integrar-airflow" not in help_text


def test_gold_consumption_rejects_mixed_public_metadata(monkeypatch):
    from etl.publicacion import consumption as gold

    monkeypatch.setattr(
        gold,
        "local_connection_status",
        lambda _: {"schema_tables": {"public": 90}, "active_gold": [], "registered_datasets": []},
    )
    with pytest.raises(ValueError, match="30 business tables"):
        gold.verify_consumption(None, "http://unused", "token")
