"""Read-only integration planning and bounded, lossless Gold row adapters."""

import json
import shutil
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

from etl.common import sha256_archivo
from etl.pipeline.historical.gold import verify_current
from etl.warehouse.gold_schema import (
    CONTRACT,
    STORAGE_CONTRACT,
    layout_signature,
    storage_signature,
)


def dataset_name(path: str) -> str:
    parts = Path(path).parts
    if parts[0] == "catalogos":
        return "catalogo_" + Path(parts[1]).stem
    return parts[0] if len(parts) > 1 else Path(parts[0]).stem


def checked_path(release: Path, relative: str) -> Path:
    path = (release / relative).resolve()
    if not path.is_relative_to(release.resolve()):
        raise ValueError("Artifact outside release")
    return path


def validate_schema(path: Path, name: str) -> None:
    from etl.warehouse.gold_schema import column_type

    schema = pq.read_schema(path).remove_metadata()
    fields = CONTRACT["tables"][name]["fields"]
    if schema.names != [f["name"] for f in fields]:
        raise ValueError("Gold columns differ from relational contract: " + name)
    # Arrow -> PostgreSQL values are verified without casting or recomputing.
    import pyarrow as pa

    for actual, expected in zip(schema, fields, strict=True):
        kind, arrow = expected["type"], actual.type
        valid = {
            "text": pa.types.is_string(arrow) or pa.types.is_large_string(arrow),
            "text_array": (
                (pa.types.is_list(arrow) or pa.types.is_large_list(arrow))
                and (
                    pa.types.is_string(arrow.value_type)
                    or pa.types.is_large_string(arrow.value_type)
                )
            )
            if pa.types.is_list(arrow) or pa.types.is_large_list(arrow)
            else False,
            "integer": pa.types.is_integer(arrow),
            "boolean": pa.types.is_boolean(arrow),
            "float": pa.types.is_float64(arrow),
            "null": pa.types.is_null(arrow),
            "decimal": (
                pa.types.is_decimal(arrow)
                and arrow.precision == expected.get("precision")
                and arrow.scale == expected.get("scale")
            ),
        }[kind]
        if not valid:
            raise ValueError(f"Incompatible type {name}.{actual.name}: {arrow}")
        column_type(expected)


def integration_plan(
    destination: Path, fingerprint: str | None = None, measurement: Path | None = None
) -> dict:
    manifest = verify_current(destination)
    if fingerprint is not None and manifest["fingerprint"] != fingerprint:
        raise ValueError("Gold release differs from approved baseline")
    release = destination / "releases" / manifest["fingerprint"]
    counts = Counter()
    parquet_bytes = 0
    for item in manifest["outputs"]:
        name = dataset_name(item["path"])
        if name not in CONTRACT["tables"]:
            raise ValueError("Unmapped Gold dataset: " + name)
        validate_schema(checked_path(release, item["path"]), name)
        parquet_bytes += checked_path(release, item["path"]).stat().st_size
        counts[name] += item["rows"]
    required = max(parquet_bytes * 4, sum(counts.values()) * 1024)
    estimate_basis = "conservative unmeasured: max(4*Parquet bytes, 1024*rows)"
    if measurement is not None:
        measured = json.loads(measurement.read_text())
        if (
            measured.get("fingerprint") != manifest["fingerprint"]
            or measured.get("layout_signature") != layout_signature()
            or measured.get("status") != "sample_measured_population_estimated_rolled_back"
            or {r["dataset"]: r["rows"] for r in measured["tables"]} != dict(counts)
        ):
            raise ValueError("Storage measurement does not match release/layout/counts")
        required = measured["estimated_database_free_bytes"]
        estimate_basis = measured["method"]
    return {
        "status": "prepared_not_loaded",
        "fingerprint": manifest["fingerprint"],
        "manifest_sha256": sha256_archivo(release / "manifest.json"),
        "relational_contract_version": CONTRACT["version"],
        "artifacts": len(manifest["outputs"]),
        "tables": dict(sorted(counts.items())),
        "quality": manifest["quality"],
        "database": "observatorio_local",
        "schema": "public",
        "physical_layout": "normalized_release_artifact_references_v2",
        "layout_signature": layout_signature(),
        "target_storage_contract_version": STORAGE_CONTRACT["version"],
        "target_storage_signature": storage_signature(),
        "estimated_database_free_bytes": required,
        "estimate_basis": estimate_basis,
        "local_free_bytes": shutil.disk_usage(destination).free,
        "load_policy": "single transaction; loading -> validated after count/key/lineage checks",
        "promotion": "not authorized by local validation; no automatic API publication",
        "migrations_executed": False,
        "rows_loaded": 0,
    }


def iter_artifact_batches(release: Path, item: dict, fingerprint: str, batch_size: int = 10000):
    """Native Decimal/arrays/nulls; batch memory bound, no database side effects."""
    if batch_size <= 0:
        raise ValueError("Positive batch size required")
    path = checked_path(release, item["path"])
    validate_schema(path, dataset_name(item["path"]))
    if sha256_archivo(path) != item["sha256"]:
        raise ValueError("Gold artifact checksum mismatch")
    offset = 0
    for batch in pq.ParquetFile(path).iter_batches(batch_size=batch_size):
        rows = batch.to_pylist()
        for row in rows:
            row.update(release_id=fingerprint, artifact_path=item["path"], artifact_row=offset)
            offset += 1
        yield rows
    if offset != item["rows"]:
        raise ValueError("Gold artifact count mismatch")
    if sha256_archivo(path) != item["sha256"]:
        raise ValueError("Gold artifact changed during streaming")
