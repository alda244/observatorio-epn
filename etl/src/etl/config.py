"""Shared paths, fiscal years, and sampling rules for the ETL."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

ETL = Path(__file__).resolve().parents[2]
RAIZ = ETL.parent


def _directorio_datos() -> Path:
    """Resolve the externally supplied data root from the environment or root .env."""
    values = {**dotenv_values(RAIZ / ".env"), **os.environ}
    value = values.get("ETL_DATOS_DIR")
    if not value:
        return ETL / "datos"
    path = Path(value).expanduser()
    return path if path.is_absolute() else (RAIZ / path).resolve()


DATOS = _directorio_datos()
CRUDO = DATOS / "crudo"
WEB = CRUDO / "web"
PLATA = DATOS / "plata"
ORO = DATOS / "oro"

ANIO_UNIVERSO = 2025
ANIO_POR_DEFECTO = ANIO_UNIVERSO
ANIO_MINIMO_COMPARABLE = 2012
COBERTURA_MINIMA_VENTAS = 50.0

PREFIJOS_TEC = ("J61", "J62", "J63", "J582")
SECCIONES = ("G", "C", "M", "K")
GRUPOS = {
    "TEC": "Tecnológicas (J61, J62, J63, J582)",
    "G": "Comercio",
    "C": "Manufactura",
    "M": "Actividades profesionales, científicas y técnicas",
    "K": "Actividades financieras y de seguros",
}
TOP_N = 50
PROFILE_PILOT_SIZE = 500


def database_url() -> str:
    """Derive the DSN from root settings; explicit environment override remains supported."""
    from sqlalchemy.engine import URL

    values = {**dotenv_values(RAIZ / ".env"), **os.environ}
    password = values.get("POSTGRES_PASSWORD")
    if (
        not password
        or values.get("POSTGRES_USER", "postgres") != "postgres"
        or values.get("POSTGRES_DB", "observatorio_local") != "observatorio_local"
    ):
        raise RuntimeError("Configura POSTGRES_USER=postgres y POSTGRES_PASSWORD en el .env raíz.")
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


def ruta_crudo(anio: int) -> Path:
    return CRUDO / str(anio)


def ruta_plata(anio: int) -> Path:
    return PLATA / str(anio)


def ruta_oro(anio: int) -> Path:
    return ORO / str(anio)


def ruta_web(anio: int) -> Path:
    return WEB / str(anio)


def preparar(anio: int) -> None:
    """Crea las carpetas de salida del año si no existen."""
    for carpeta in (ruta_plata(anio), ruta_oro(anio), ruta_web(anio)):
        carpeta.mkdir(parents=True, exist_ok=True)
