"""Bounded Parquet writers and durable local publication primitives."""

from __future__ import annotations

import hashlib
import json
import os
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

VALUE = pa.decimal128(38, 6)
RATIO = pa.decimal128(38, 12)


def identity(*parts: object) -> str:
    return hashlib.sha256(
        json.dumps(parts, ensure_ascii=False, default=str, sort_keys=True).encode()
    ).hexdigest()


def stored_decimal(value: Decimal | None, scale: int = 6, rounded: bool = False) -> Decimal | None:
    if value is None or not value.is_finite():
        return None
    with localcontext() as ctx:
        ctx.prec = 90
        try:
            quantized = value.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_EVEN)
        except InvalidOperation:
            return None
        if (not rounded and quantized != value) or abs(quantized) >= Decimal(10) ** (38 - scale):
            return None
        return quantized


class RowsWriter:
    """Fixed schema, bounded Python buffers; no all-years materialization."""

    def __init__(self, path: Path, schema: pa.Schema, provenance: dict, batch_size: int = 10000):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.schema = schema.with_metadata(
            {
                b"observatorio.provenance": json.dumps(
                    provenance, sort_keys=True, default=str
                ).encode()
            }
        )
        self.writer = pq.ParquetWriter(path, self.schema, compression="zstd")
        self.buffer: list[dict] = []
        self.batch_size = batch_size
        self.rows = 0

    def append(self, row: dict) -> None:
        self.buffer.append(row)
        if len(self.buffer) >= self.batch_size:
            self.flush()

    def flush(self) -> None:
        if self.buffer:
            self.writer.write_table(pa.Table.from_pylist(self.buffer, schema=self.schema))
            self.rows += len(self.buffer)
            self.buffer.clear()

    def close(self) -> None:
        self.flush()
        self.writer.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def atomic_json(path: Path, value: dict) -> None:
    temporary = path.with_name("." + path.name + ".tmp")
    with temporary.open("w") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
