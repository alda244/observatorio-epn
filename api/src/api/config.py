import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def setting(name: str, default=None):
    from dotenv import dotenv_values

    return os.getenv(name, dotenv_values(ROOT / ".env").get(name, default))


def database_url() -> str:
    from sqlalchemy.engine import URL

    from api.releases.security import ReleaseError

    password = setting("POSTGRES_PASSWORD")
    if (
        not password
        or setting("POSTGRES_USER", "postgres") != "postgres"
        or setting("POSTGRES_DB", "observatorio_local") != "observatorio_local"
    ):
        raise ReleaseError(503, "Conexión local postgres no configurada")
    return URL.create(
        "postgresql+psycopg",
        username="postgres",
        password=password,
        host=setting("POSTGRES_HOST") or "127.0.0.1",
        port=int(setting("POSTGRES_PUERTO") or 5432),
        database=setting("POSTGRES_DB") or "observatorio_local",
    ).render_as_string(hide_password=False)


def ranking_manifest() -> Path:
    data_root = Path(setting("ETL_DATOS_DIR", str(ROOT / "etl/datos"))).expanduser()
    if not data_root.is_absolute():
        data_root = (ROOT / data_root).resolve()
    default = data_root / "crudo/MANIFEST.csv"
    return Path(os.getenv("API_RANKING_MANIFEST", str(default)))
