"""Local configuration migration must preserve A and effective authentication."""

import base64
import importlib.util
import json
from pathlib import Path

import pytest
from dotenv import dotenv_values

SPEC = importlib.util.spec_from_file_location(
    "prepare_environment",
    Path(__file__).resolve().parents[2] / "infra/scripts/prepare_environment.py",
)
PREPARE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PREPARE)


def test_prepare_migrates_credentials_and_is_idempotent(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "POSTGRES_CLAVE_DATOS=old\nPOSTGRES_CLAVE_ASISTENTE=preserved\n"
        "AIRFLOW_WEB_PASSWORD=airflow\nAPI_PRIVATE_TOKEN="
        + "t" * 32
        + "\n"
        + "AIRFLOW_FERNET_KEY="
        + base64.urlsafe_b64encode(b"k" * 32).decode()
        + "\n"
    )
    runtime = tmp_path / ".local/airflow"
    runtime.mkdir(parents=True)
    (runtime / "auth-passwords.json").write_text('{"admin":"old","other":"preserved"}')
    result = PREPARE.prepare(tmp_path)
    values = dotenv_values(env)
    assert values["POSTGRES_USER"] == values["POSTGRES_PASSWORD"] == "postgres"
    assert values["POSTGRES_CLAVE_ASISTENTE"] == "preserved"
    assert "POSTGRES_CLAVE_DATOS" not in values
    assert values["API_PRIVATE_TOKEN"] == "t" * 32
    assert json.loads((runtime / "auth-passwords.json").read_text()) == {
        "admin": "airflow",
        "other": "preserved",
    }
    assert result["server_password_changed"] is False
    before = env.read_bytes()
    assert PREPARE.prepare(tmp_path)["generated_secret_keys"] == []
    assert env.read_bytes() == before
    assert env.stat().st_mode & 0o777 == 0o600


def test_invalid_secret_does_not_partially_migrate_environment(tmp_path):
    env = tmp_path / ".env"
    env.write_text("API_PRIVATE_TOKEN=short\nPOSTGRES_CLAVE_DATOS=preserved\n")
    before = env.read_bytes()
    with pytest.raises(ValueError, match="at least 32"):
        PREPARE.prepare(tmp_path)
    assert env.read_bytes() == before
    assert not (tmp_path / ".local").exists()


def test_runtime_symlink_fails_before_environment_write(tmp_path):
    runtime = tmp_path / ".local/airflow"
    runtime.mkdir(parents=True)
    target = tmp_path / "untouched"
    target.write_text("sentinel")
    (runtime / "config.json").symlink_to(target)
    with pytest.raises(ValueError, match="symlinks"):
        PREPARE.prepare(tmp_path)
    assert target.read_text() == "sentinel"
    assert not (tmp_path / ".env").exists()


def test_connection_uses_root_settings_and_escapes_password(monkeypatch, tmp_path):
    from sqlalchemy.engine import make_url

    from etl import config

    monkeypatch.setattr(config, "RAIZ", tmp_path)
    monkeypatch.setenv("POSTGRES_USER", "postgres")
    monkeypatch.setenv("POSTGRES_PASSWORD", "local@password:/?#")
    monkeypatch.setenv("POSTGRES_DB", "observatorio_local")
    url = make_url(config.database_url())
    assert url.username == "postgres"
    assert url.password == "local@password:/?#"
    monkeypatch.setenv("POSTGRES_USER", "rol_datos")
    with pytest.raises(RuntimeError, match="POSTGRES_USER"):
        config.database_url()
    from etl.pipeline.load import motor

    with pytest.raises(ValueError, match="requiere postgres"):
        motor("postgresql+psycopg://rol_datos:fixture@localhost/observatorio_local")


def test_fresh_fernet_key_is_valid_and_idempotent(tmp_path):
    result = PREPARE.prepare(tmp_path)
    first = dotenv_values(tmp_path / ".env")["AIRFLOW_FERNET_KEY"]
    assert "AIRFLOW_FERNET_KEY" in result["generated_secret_keys"]
    assert len(base64.urlsafe_b64decode(first)) == 32
    assert PREPARE.prepare(tmp_path)["generated_secret_keys"] == []
    assert dotenv_values(tmp_path / ".env")["AIRFLOW_FERNET_KEY"] == first


def test_existing_runtime_without_root_fernet_key_fails_closed(tmp_path):
    env = tmp_path / ".env"
    env.write_text("API_PRIVATE_TOKEN=" + "t" * 32 + "\n")
    runtime = tmp_path / ".local/airflow"
    runtime.mkdir(parents=True)
    (runtime / "auth-passwords.json").write_text('{"admin":"preserved"}')
    before = env.read_bytes()
    with pytest.raises(ValueError, match="Import the existing Airflow Fernet key"):
        PREPARE.prepare(tmp_path)
    assert env.read_bytes() == before
    assert (runtime / "auth-passwords.json").read_text() == '{"admin":"preserved"}'
