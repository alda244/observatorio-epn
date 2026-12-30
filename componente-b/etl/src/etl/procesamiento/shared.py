"""Helpers compartidos por los limpiadores Bronze -> Plata de esta capa."""

from __future__ import annotations

import io
import json
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq

from etl import config

CRUDO_SCVS = config.CRUDO / "scvs"
CRUDO_INEC = config.CRUDO / "inec"
CRUDO_BCE = config.CRUDO / "bce"
PLATA_HISTORICO = config.PLATA / "historico"

MONEY = pl.Decimal(38, 6)


def decode_latin1(path: Path) -> io.BytesIO:
    """Decodifica un archivo Latin-1 y lo reempaqueta como bytes UTF-8.

    Polars nunca debe inferir la codificación de un archivo con nombre, porque reabre como UTF-8 y
    sustituye los caracteres Latin-1 en vez de fallar.
    """
    utf8 = path.read_bytes().decode("latin-1").encode("utf-8")
    return io.BytesIO(utf8)


def money_expr(column: str) -> pl.Expr:
    """Normaliza un token monetario con coma decimal a `MONEY`, sin redondear.

    Un token que no cumple el patrón numérico se vuelve nulo explícito, nunca
    cero; quien llame debe comparar contra la columna cruda para distinguir
    "vacío" de "token inválido".
    """
    return (
        pl.col(column)
        .cast(pl.String)
        .str.strip_chars()
        .str.replace(r"^(-?),", "${1}0,")
        .str.replace(",", ".", literal=True)
        .cast(MONEY, strict=False)
    )


def write_parquet(frame: pl.DataFrame, destination: Path, provenance: dict) -> None:
    """Escribe Parquet zstd con la procedencia incrustada en los metadatos."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    table = frame.to_arrow()
    table = table.replace_schema_metadata(
        {b"observatorio.provenance": json.dumps(provenance, sort_keys=True, default=str).encode()}
    )
    pq.write_table(table, destination, compression="zstd", version="2.6")


def quality_summary(frame: pl.DataFrame, money_columns: list[str]) -> dict:
    """Nulos y ceros por columna monetaria, para el informe de calidad."""
    n = frame.height
    summary = {}
    for column in money_columns:
        if column not in frame.columns:
            continue
        nulls = frame[column].null_count()
        zeros = frame.filter(pl.col(column) == 0).height if n else 0
        summary[column] = {
            "nulos": nulls,
            "nulos_pct": round(100 * nulls / n, 2) if n else 0.0,
            "ceros": zeros,
            "ceros_pct": round(100 * zeros / n, 2) if n else 0.0,
        }
    return summary
