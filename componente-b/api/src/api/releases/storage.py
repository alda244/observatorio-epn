"""Adaptador de solo lectura. Verifica el mismo descriptor antes de transmitir bytes."""

import hashlib
import os
import re
from decimal import Decimal
from heapq import nsmallest
from pathlib import Path

from api.releases.security import ReleaseError

MEDIA = {
    "csv": "text/csv",
    "parquet": "application/vnd.apache.parquet",
    "dictionary": "application/json",
    "methodology": "application/json",
}


def verified_file(obj):
    configured = os.getenv("API_RELEASE_STORAGE_ROOT")
    if not configured:
        raise ReleaseError(503, "Almacenamiento no configurado")
    root = Path(configured)
    area, key = obj["area"], obj["object_key"]
    if root.is_symlink() or area not in {"artifacts", "exports"}:
        raise ReleaseError(503, "Distribución no disponible")
    parts = key.split("/")
    if any(x in {"", ".", ".."} or not re.fullmatch(r"[A-Za-z0-9_.-]+", x) for x in parts):
        raise ReleaseError(503, "Distribución no disponible")
    path = root / area
    for part in parts:
        if path.is_symlink():
            raise ReleaseError(503, "Distribución no disponible")
        path = path / part
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve() / area):
        raise ReleaseError(503, "Distribución no disponible")
    try:
        stream = os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb")
    except OSError:
        raise ReleaseError(503, "Distribución no disponible") from None
    try:
        if (
            os.fstat(stream.fileno()).st_size != obj["bytes"]
            or hashlib.file_digest(stream, "sha256").hexdigest() != obj["sha256"]
        ):
            raise ReleaseError(503, "Integridad de distribución no disponible")
        stream.seek(0)
        return stream
    except BaseException:
        stream.close()
        raise


def chunks(stream):
    try:
        while block := stream.read(65536):
            yield block
    finally:
        stream.close()


def exact_payload(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        raise ReleaseError(503, "Un valor financiero no conserva precisión exacta")
    if isinstance(value, dict):
        return {k: exact_payload(v) for k, v in value.items()}
    if isinstance(value, list):
        return [exact_payload(v) for v in value]
    return value


def parquet_page(obj, release, *, after, limit, category=None, pilot=None, entity=None):
    """Bounded page over a verified frozen legacy distribution; no SQL payload copy."""
    import pyarrow.parquet as pq

    total = 0
    with verified_file(obj) as stream:
        parquet = pq.ParquetFile(stream)
        if parquet.metadata.num_rows != release["record_count"]:
            raise ReleaseError(503, "Conteo de distribución inconsistente")

        def candidates():
            nonlocal total
            for batch in parquet.iter_batches(batch_size=1024):
                for raw in batch.to_pylist():
                    row = exact_payload(raw)
                    identifier = (
                        row.get("expediente")
                        if release["kind"] == "scvs_financial"
                        else row.get("id")
                    )
                    if type(identifier) is not int or identifier <= 0:
                        raise ReleaseError(503, "Identidad de distribución inválida")
                    if str(row.get("anio", release["period"])) != release["period"]:
                        raise ReleaseError(503, "Periodo de distribución inconsistente")
                    if category is not None and row.get("grupo") != category:
                        continue
                    if pilot is not None and row.get("en_piloto") is not pilot:
                        continue
                    if entity is not None and identifier != entity:
                        continue
                    total += 1
                    if identifier > after:
                        yield {"entity_id": identifier, "payload": row}

        rows = nsmallest(limit + 1, candidates(), key=lambda r: r["entity_id"])
    return rows, total
