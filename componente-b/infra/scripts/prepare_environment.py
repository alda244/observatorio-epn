"""Prepare the private Component B environment; never print generated secrets."""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import urllib.error
import urllib.request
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
    "ETL_DATOS_DIR": ".local/datos",
}
SECRET_KEYS = ("API_PRIVATE_TOKEN", "API_CURSOR_SECRET", "AIRFLOW_JWT_SECRET", "AIRFLOW_FERNET_KEY")
RETIRED_KEYS = (
    "POSTGRES_CLAVE_DATOS",
    "POSTGRES_CLAVE_API",
    "POSTGRES_CLAVE_API_PRIVADO",
    "POSTGRES_CLAVE_AIRFLOW",
    "ETL_BASE_DE_DATOS",
    "API_DATABASE_URL",
    "API_PRIVATE_DATABASE_URL",
    "API_RELEASE_DATABASE_URL",
)


def prepare(root: Path = ROOT, *, importar_env: Path | None = None) -> dict:
    env, legacy = root / ".env", root / "etl/.env"
    if env.is_symlink() or legacy.is_symlink():
        raise ValueError("Environment files cannot be symlinks")
    existing = dict(dotenv_values(env)) if env.exists() else {}
    old = dict(dotenv_values(legacy)) if legacy.exists() else {}
    merged = dict(existing)
    if importar_env is not None:
        if env.exists() or legacy.exists():
            raise ValueError("El entorno de B ya existe. No se sobrescribirá.")
        if importar_env.is_symlink() or not importar_env.is_file():
            raise ValueError("Se requiere un archivo de entorno existente")
        anterior = dotenv_values(importar_env)
        permitidas = (
            set(DEFAULTS)
            | set(SECRET_KEYS)
            | {
                "OBSERVATORIO_UID",
                "ETL_ALMACENAMIENTO",
                "API_PUERTO",
                "API_RELEASE_STORAGE_ROOT",
                "API_RANKING_MANIFEST",
                "API_BASE_URL",
                "CKAN_API_URL",
                "CKAN_API_KEY",
                "AIRFLOW_PORT",
            }
        )
        merged = {k: v for k, v in anterior.items() if k in permitidas and v}
        merged.setdefault("ETL_DATOS_DIR", "etl/datos")
        merged.setdefault("ETL_ALMACENAMIENTO", ".local/storage")
        if not merged.get("AIRFLOW_FERNET_KEY"):
            raise ValueError("Falta la clave Fernet original")
        for key in (
            "ETL_DATOS_DIR",
            "ETL_ALMACENAMIENTO",
            "API_RELEASE_STORAGE_ROOT",
            "API_RANKING_MANIFEST",
        ):
            if key in merged:
                merged[key] = str(
                    (importar_env.resolve().parent / Path(merged[key]).expanduser()).resolve()
                )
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
        if not merged.get(key):
            merged[key] = value
    if merged["POSTGRES_DB"] != "observatorio_local" or merged["POSTGRES_USER"] != "postgres":
        raise ValueError("Only observatorio_local is supported for business data")
    merged.setdefault("OBSERVATORIO_UID", str(os.getuid()))
    if (
        not merged.get("AIRFLOW_FERNET_KEY")
        and (root / ".local/airflow/auth-passwords.json").exists()
    ):
        raise ValueError("Import the existing Airflow Fernet key before preparing this runtime")
    generated = []
    # Un secreto que figura en .env.example (versionado) es público: se regenera, salvo la clave
    # Fernet, que cifra datos existentes de Airflow y no puede cambiarse sin migrarlos.
    published = {
        key: value
        for key, value in dotenv_values(root / ".env.example").items()
        if key in SECRET_KEYS and value
    }
    rotated = [
        key
        for key in SECRET_KEYS
        if key != "AIRFLOW_FERNET_KEY"
        and merged.get(key)
        and any(merged[key] in value or value in merged[key] for value in published.values())
    ]
    for key in rotated:
        merged[key] = None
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
    # Match the effective SimpleAuthManager account to the Component B environment.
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
        "rotated_publicly_known_secrets": rotated,
        "retired_generated_files": retired,
        "server_password_changed": False,
        "assistant_credentials_changed": False,
    }


# Variable -> servicios donde debe coincidir con el `.env` de B, la única fuente local.
RUNTIME_SECRETS = {
    "API_PRIVATE_TOKEN": ("api", "airflow"),
    "API_CURSOR_SECRET": ("api",),
    "POSTGRES_PASSWORD": ("db", "api", "airflow"),
}
PRIVATE_PROBE = "http://127.0.0.1:8001/v1/privado/empresas/ranking?limite=1"


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:12]


# Orden de rotación: primero lo que no tiene dependencias externas y al final la contraseña de
# PostgreSQL, que exige cambiar el rol antes de reiniciar los servicios.
ROTATION = (
    ("API_CURSOR_SECRET", "api", "Se invalidan los cursores de paginación emitidos."),
    (
        "API_PRIVATE_TOKEN",
        "api, airflow, clientes privados",
        "Los clientes privados necesitan el nuevo token.",
    ),
    ("AIRFLOW_JWT_SECRET", "airflow", "Se cierran las sesiones abiertas de Airflow."),
    ("AIRFLOW_WEB_PASSWORD", "airflow (auth-passwords.json)", "Nueva contraseña de la interfaz."),
    (
        "POSTGRES_PASSWORD",
        "db, api, airflow, etl",
        "Requiere ALTER ROLE postgres antes de reiniciar.",
    ),
)


def _history(root: Path) -> str:
    """Texto de todas las versiones de los archivos de entorno en el historial de git."""
    done = subprocess.run(
        [
            "git",
            "log",
            "--all",
            "-p",
            "--format=",
            "--",
            ".env.example",
            ".env",
            "etl/.env",
            ":(top).env.example",
            ":(top).env",
            ":(top)etl/.env",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout


def _assigned(text: str, value: str) -> bool:
    """El valor aparece dentro del valor de una asignación `CLAVE=...` (también como parte de
    un valor más largo, que lo deja igualmente expuesto)."""
    if not value:
        return False
    pattern = rf"^[+-]?\s*[A-Z0-9_]+=.*{re.escape(value)}"
    return re.search(pattern, text, re.MULTILINE) is not None


def rotation_plan(root: Path = ROOT, *, history=_history) -> dict:
    """Plan de rotación de solo lectura: qué secretos aparecen en el historial publicado, sus
    consumidores, el orden, la verificación y la recuperación. No cambia nada ni imprime valores."""
    values = dotenv_values(root / ".env")
    text = history(root)
    secrets_plan = []
    for order, (key, consumers, effect) in enumerate(ROTATION, 1):
        value = values.get(key) or ""
        secrets_plan.append(
            {
                "orden": order,
                "secreto": key,
                "huella": _digest(value) if value else None,
                "publicado_en_historial": _assigned(text, value),
                "consumidores": consumers,
                "efecto": effect,
            }
        )
    return {
        "status": "plan_de_rotacion",
        "secretos": secrets_plan,
        "fernet_publicada": _assigned(text, values.get("AIRFLOW_FERNET_KEY") or ""),
        "pasos": [
            "1. Detener escrituras: no lanzar DAGs durante la rotación.",
            "2. Vaciar en .env los secretos publicados (nunca AIRFLOW_FERNET_KEY).",
            "3. uv run python infra/scripts/prepare_environment.py (genera los vacíos).",
            "4. Si cambia POSTGRES_PASSWORD: ALTER ROLE postgres PASSWORD con el valor de .env.",
            "5. docker compose up -d --force-recreate api airflow",
            "6. uv run python infra/scripts/prepare_environment.py --verify",
            "7. Entregar el nuevo API_PRIVATE_TOKEN a los clientes privados por un canal privado.",
        ],
        "verificacion": "--verify: environment_consistent, HTTP 200 con token y 401 sin él.",
        "recuperacion": (
            ".env es la fuente de verdad: si un servicio falla, se vuelve a sincronizar con él "
            "(ALTER ROLE con el valor de .env y recreación de api y airflow). No se restauran "
            "valores anteriores porque ya son públicos."
        ),
    }


def _container_value(service: str, key: str, root: Path) -> str:
    done = subprocess.run(
        ["docker", "compose", "exec", "-T", service, "sh", "-c", f'printf %s "${key}"'],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout


def _status(url: str, token: str | None) -> int:
    request = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {token}"} if token else {}
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def verify(root: Path = ROOT, *, container_value=_container_value, status=_status) -> dict:
    """Compara `.env` con los contenedores en ejecución y prueba la autenticación real.

    Solo informa coincidencias, huellas truncadas y códigos HTTP; nunca el valor de un secreto.
    El valor se lee con el analizador de dotenv, que quita las comillas con que se guarda."""
    values = dotenv_values(root / ".env")
    secrets_check = {
        key: {
            service: container_value(service, key, root) == values.get(key) for service in services
        }
        for key, services in RUNTIME_SECRETS.items()
    }
    token = values.get("API_PRIVATE_TOKEN")
    auth = {"con_token": status(PRIVATE_PROBE, token), "sin_token": status(PRIVATE_PROBE, None)}
    ok = all(all(v.values()) for v in secrets_check.values())
    ok = ok and auth["con_token"] == 200 and auth["sin_token"] == 401
    return {
        "status": "environment_consistent" if ok else "environment_inconsistent",
        "coinciden_con_env": secrets_check,
        "autenticacion_http": auth,
        "huella_token": _digest(token or ""),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify", action="store_true", help="Comprueba .env, contenedores y autenticación"
    )
    parser.add_argument(
        "--plan", action="store_true", help="Plan de rotación de solo lectura, sin valores"
    )
    parser.add_argument("--importar-env", type=Path, help="Importar una vez la configuración de B")
    arguments = parser.parse_args()
    if arguments.importar_env and (arguments.plan or arguments.verify):
        parser.error("La importación se ejecuta por separado")
    if arguments.plan:
        result = rotation_plan()
    else:
        result = verify() if arguments.verify else prepare(importar_env=arguments.importar_env)
    print(json.dumps(result, ensure_ascii=False))
    if arguments.verify and result["status"] != "environment_consistent":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
