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


def test_verify_reports_matches_and_status_codes_without_exposing_secrets(tmp_path):
    token = "t" * 32
    (tmp_path / ".env").write_text(
        f"API_PRIVATE_TOKEN='{token}'\nAPI_CURSOR_SECRET='{'c' * 32}'\n"
        "POSTGRES_PASSWORD='postgres'\n"
    )

    def container(service, key, root):
        return {"API_PRIVATE_TOKEN": token, "API_CURSOR_SECRET": "c" * 32}.get(key, "postgres")

    ok = PREPARE.verify(
        tmp_path,
        container_value=container,
        status=lambda url, bearer: 200 if bearer == token else 401,
    )
    assert ok["status"] == "environment_consistent"
    assert ok["autenticacion_http"] == {"con_token": 200, "sin_token": 401}
    assert token not in json.dumps(ok) and len(ok["huella_token"]) == 12
    drift = PREPARE.verify(
        tmp_path,
        container_value=lambda s, k, r: "otro" if k == "API_PRIVATE_TOKEN" else container(s, k, r),
        status=lambda url, bearer: 401,
    )
    assert drift["status"] == "environment_inconsistent"
    assert drift["coinciden_con_env"]["API_PRIVATE_TOKEN"] == {"api": False, "airflow": False}


def test_compose_has_no_insecure_default_for_secrets():
    compose = (Path(__file__).resolve().parents[2] / "docker-compose.yml").read_text()
    assert "cambie-este" not in compose
    for key in ("API_PRIVATE_TOKEN", "API_CURSOR_SECRET", "AIRFLOW_JWT_SECRET"):
        assert f"${{{key}:?" in compose


def test_example_has_no_secret_values_and_published_secrets_are_rotated(tmp_path):
    root = Path(__file__).resolve().parents[2]
    example = dotenv_values(root / ".env.example")
    for key in (
        "API_PRIVATE_TOKEN",
        "API_CURSOR_SECRET",
        "AIRFLOW_JWT_SECRET",
        "AIRFLOW_FERNET_KEY",
    ):
        assert not example.get(key), f"{key} no debe tener valor en .env.example"

    (tmp_path / ".env.example").write_text("API_PRIVATE_TOKEN='" + "p" * 40 + "'\n")
    (tmp_path / ".env").write_text(
        f"API_PRIVATE_TOKEN='{'p' * 40}'\nAPI_CURSOR_SECRET='{'c' * 32}'\n"
        f"AIRFLOW_FERNET_KEY='{base64.urlsafe_b64encode(b'k' * 32).decode()}'\n"
    )
    result = PREPARE.prepare(tmp_path)
    values = dotenv_values(tmp_path / ".env")
    assert result["rotated_publicly_known_secrets"] == ["API_PRIVATE_TOKEN"]
    assert values["API_PRIVATE_TOKEN"] != "p" * 40 and len(values["API_PRIVATE_TOKEN"]) >= 32
    assert values["API_CURSOR_SECRET"] == "c" * 32  # no estaba publicado: se conserva
    assert PREPARE.prepare(tmp_path)["rotated_publicly_known_secrets"] == []


def test_rotation_plan_detects_published_assignments_without_printing_values(tmp_path):
    secret, private = "a" * 64, "b" * 64
    (tmp_path / ".env").write_text(
        f"API_CURSOR_SECRET='{secret}'\nAPI_PRIVATE_TOKEN='{private}'\n"
        "POSTGRES_PASSWORD='postgres'\nAIRFLOW_FERNET_KEY='" + "c" * 44 + "'\n"
    )
    history = (
        f"+API_CURSOR_SECRET={secret}-sufijo\n+NOTA=el token {private[:8]} no\n"
        "-POSTGRES_PASSWORD='postgres'\n"
    )
    plan = PREPARE.rotation_plan(tmp_path, history=lambda root: history)
    by_key = {s["secreto"]: s for s in plan["secretos"]}
    assert by_key["API_CURSOR_SECRET"]["publicado_en_historial"] is True
    assert by_key["API_PRIVATE_TOKEN"]["publicado_en_historial"] is False
    assert by_key["POSTGRES_PASSWORD"]["publicado_en_historial"] is True
    assert by_key["AIRFLOW_WEB_PASSWORD"]["huella"] is None
    assert plan["fernet_publicada"] is False
    assert [s["orden"] for s in plan["secretos"]] == [1, 2, 3, 4, 5]
    assert secret not in json.dumps(plan) and private not in json.dumps(plan)


def test_importar_entorno_solo_copia_claves_de_b(tmp_path):
    origen = tmp_path / ".env"
    clave = base64.urlsafe_b64encode(b"f" * 32).decode()
    origen.write_text(
        f"AIRFLOW_FERNET_KEY={clave}\nETL_DATOS_DIR=.local/datos\n"
        "POSTGRES_CLAVE_ASISTENTE=ajena\nCKAN_API_KEY=privada\nAIRFLOW_PORT=8181\n"
    )
    contenido = origen.read_bytes()
    b = tmp_path / "componente-b"
    b.mkdir()
    PREPARE.prepare(b, importar_env=origen)
    valores = dotenv_values(b / ".env")
    assert valores["AIRFLOW_FERNET_KEY"] == clave
    assert valores["ETL_DATOS_DIR"] == str(tmp_path / ".local/datos")
    assert valores["CKAN_API_KEY"] == "privada" and valores["AIRFLOW_PORT"] == "8181"
    assert "POSTGRES_CLAVE_ASISTENTE" not in valores
    assert origen.read_bytes() == contenido
    with pytest.raises(ValueError, match="ya existe"):
        PREPARE.prepare(b, importar_env=origen)


def test_b_no_lee_el_entorno_del_monorepo(tmp_path):
    (tmp_path / ".env").write_text("POSTGRES_DB=otra\nCKAN_API_KEY=ajena\n")
    b = tmp_path / "componente-b"
    b.mkdir()
    PREPARE.prepare(b)
    valores = dotenv_values(b / ".env")
    assert valores["POSTGRES_DB"] == "observatorio_local"
    assert "CKAN_API_KEY" not in valores
