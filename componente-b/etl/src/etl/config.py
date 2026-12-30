"""Shared paths, fiscal years, and sampling rules for the ETL."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

ETL = Path(__file__).resolve().parents[2]
RAIZ = ETL.parent


def _directorio_datos() -> Path:
    """Resolve the externally supplied data root from the environment or Component B .env."""
    values = {**dotenv_values(RAIZ / ".env"), **os.environ}
    value = values.get("ETL_DATOS_DIR")
    if not value:
        return ETL / "datos"
    path = Path(value).expanduser()
    return path if path.is_absolute() else (RAIZ / path).resolve()


DATOS = _directorio_datos()
CRUDO = DATOS / "crudo"
PLATA = DATOS / "plata"
ORO = DATOS / "oro"

PREFIJOS_TEC = ("J61", "J62", "J63", "J582")
SECCIONES = ("G", "C", "M", "K")


def database_url() -> str:
    """Derive the DSN from Component B settings; explicit environment override remains supported."""
    from sqlalchemy.engine import URL

    values = {**dotenv_values(RAIZ / ".env"), **os.environ}
    password = values.get("POSTGRES_PASSWORD")
    if (
        not password
        or values.get("POSTGRES_USER", "postgres") != "postgres"
        or values.get("POSTGRES_DB", "observatorio_local") != "observatorio_local"
    ):
        raise RuntimeError(
            "Configura POSTGRES_USER=postgres y POSTGRES_PASSWORD en el .env de componente-b."
        )
    return URL.create(
        "postgresql+psycopg",
        username="postgres",
        password=password,
        host=values.get("POSTGRES_HOST") or "127.0.0.1",
        port=int(values.get("POSTGRES_PUERTO") or 5432),
        database=values.get("POSTGRES_DB") or "observatorio_local",
    ).render_as_string(hide_password=False)


def almacenamiento() -> Path:
    """Raíz del almacenamiento local de objetos (bronze/quarantine); configurable por entorno."""
    valor = os.getenv("ETL_ALMACENAMIENTO") or dotenv_values(RAIZ / ".env").get(
        "ETL_ALMACENAMIENTO"
    )
    return Path(valor) if valor else RAIZ / ".local/storage"
