"""Prepare the single academic-local .env and runtime; never print generated secrets."""

import argparse
import base64
import json
import os
import secrets
from pathlib import Path

from dotenv import dotenv_values, set_key, unset_key
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
DEFAULTS = {
    "POSTGRES_USER": "postgres",
    "POSTGRES_PASSWORD": "postgres",
    "POSTGRES_DB": "observatorio_local",
    "POSTGRES_HOST": "127.0.0.1",
    "POSTGRES_PUERTO": "5432",
    "AIRFLOW_WEB_PASSWORD": "airflow",
}
SECRET_KEYS = ("API_PRIVATE_TOKEN", "API_CURSOR_SECRET", "AIRFLOW_JWT_SECRET", "AIRFLOW_FERNET_KEY")
RETIRED_KEYS = (
    "POSTGRES_CLAVE_DATOS",
    "POSTGRES_CLAVE_API",
    "POSTGRES_CLAVE_API_PRIVADO",
    "POSTGRES_CLAVE_DBT",
    "POSTGRES_CLAVE_AIRFLOW",
    "ETL_BASE_DE_DATOS",
    "API_DATABASE_URL",
    "API_PRIVATE_DATABASE_URL",
    "API_RELEASE_DATABASE_URL",
)


def prepare(root: Path = ROOT) -> dict:
    env, legacy = root / ".env", root / "etl/.env"
    if env.is_symlink() or legacy.is_symlink():
        raise ValueError("Environment files cannot be symlinks")
    existing = dict(dotenv_values(env)) if env.exists() else {}
    old = dict(dotenv_values(legacy)) if legacy.exists() else {}
    merged = dict(existing)
    for key, value in old.items():
        if key in RETIRED_KEYS:
            if key.endswith("DATABASE_URL") or key == "ETL_BASE_DE_DATOS":
                url = make_url(value)
                if url.database != "observatorio_local":
                    raise ValueError("Legacy database requires manual review")
            continue
        if merged.get(key) and merged[key] != value:
            raise ValueError("Conflicting local setting: " + key)
        merged[key] = value
    # Explicitly approved local connection; does NOT change the server password.
    for key, value in DEFAULTS.items():
        if key in {"POSTGRES_USER", "POSTGRES_PASSWORD"} or not merged.get(key):
            merged[key] = value
    if merged["POSTGRES_DB"] != "observatorio_local":
        raise ValueError("Only observatorio_local is supported for business data")
    merged.setdefault("OBSERVATORIO_UID", str(os.getuid()))
    if (
        not merged.get("AIRFLOW_FERNET_KEY")
        and (root / ".local/airflow/auth-passwords.json").exists()
    ):
        raise ValueError("Import the existing Airflow Fernet key before preparing this runtime")
    generated = []
    for key in SECRET_KEYS:
        if not merged.get(key):
            merged[key] = (
                base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
                if key == "AIRFLOW_FERNET_KEY"
                else secrets.token_hex(32)
            )
            generated.append(key)
        if len(merged[key]) < 32:
            raise ValueError("Secret requires at least 32 characters: " + key)
    try:
        for key in merged["AIRFLOW_FERNET_KEY"].split(","):
            encoded = key.encode()
            decoded = base64.b64decode(encoded, altchars=b"-_", validate=True)
            if len(decoded) != 32 or base64.urlsafe_b64encode(decoded) != encoded:
                raise ValueError("Invalid Airflow Fernet key")
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid Airflow Fernet key") from exc
    runtime = root / ".local/airflow"
    auth = runtime / "auth-passwords.json"
    if runtime.is_symlink() or any(
        (runtime / name).is_symlink() for name in ("config.json", "auth-passwords.json")
    ):
        raise ValueError("Runtime files cannot be symlinks")
    passwords = json.loads(auth.read_text()) if auth.exists() else {}
    if not isinstance(passwords, dict):
        raise ValueError("Expected Airflow password mapping")
    passwords["admin"] = merged["AIRFLOW_WEB_PASSWORD"]
    env.parent.mkdir(parents=True, exist_ok=True)
    if not env.exists():
        env.touch(mode=0o600)
    for key, value in merged.items():
        if key not in RETIRED_KEYS and existing.get(key) != value:
            set_key(str(env), key, value or "", quote_mode="always")
    for key in RETIRED_KEYS:
        if key in existing:
            unset_key(str(env), key)
    os.chmod(env, 0o600)
    runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Match the effective SimpleAuthManager account to the root environment.
    descriptor = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        json.dump(passwords, stream)
    os.chmod(auth, 0o600)
    retired = []
    unused_config = runtime / "config.json"
    if unused_config.exists():
        unused_config.unlink()
        retired.append(".local/airflow/config.json")
    unused = runtime / "web-passwords.json"
    if unused.exists() and not unused.is_symlink():
        if json.loads(unused.read_text()) == {"observatorio": existing.get("AIRFLOW_WEB_PASSWORD")}:
            unused.unlink()
            retired.append(".local/airflow/web-passwords.json")
    if legacy.exists():
        legacy.unlink()
        retired.append("etl/.env")
    return {
        "status": "academic_local_environment_prepared",
        "generated_secret_keys": generated,
        "retired_generated_files": retired,
        "server_password_changed": False,
        "assistant_credentials_changed": False,
    }


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(prepare(), ensure_ascii=False))


if __name__ == "__main__":
    main()
