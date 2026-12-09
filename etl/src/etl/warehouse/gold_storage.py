"""Bounded sampling of Gold and real PostgreSQL tuple/index sizes in pg_temp.

Measured sample sizes are separate from full-population extrapolations. No
financial transformation, production DDL, retention, or infrastructure change.
"""

from collections import defaultdict
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq
from sqlalchemy import BigInteger, Column, MetaData, Table, Text, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from etl.pipeline.historical.gold import verify_current
from etl.warehouse.gold import dataset_name
from etl.warehouse.gold_load import copy_rows
from etl.warehouse.gold_schema import CONTRACT, column_type, layout_signature, tables


def logical_redundancy(directory):
    result = {}
    for family in ("medida_observada", "medida_conciliada", "ratio_oficial"):
        scan = pl.scan_parquet(str(directory / family / "*.parquet"))
        result[family] = {
            "status_counts": dict(scan.group_by("status").len().collect().iter_rows())
        }
        if family == "ratio_oficial":
            canonical_missing = (
                (pl.col("status") == "missing")
                & pl.all_horizontal(
                    [pl.col(c).is_null() for c in ["value", "value_exact", "raw_value"]]
                )
                & ~pl.col("storage_rounded")
            )
            result[family]["canonical_missing_rows"] = (
                scan.select(canonical_missing.sum()).collect().item()
            )
            keys = ["expediente", "anio", "edition", "ratio"]
            active = scan.filter(pl.col("active_edition")).select(
                *keys, "origin", "value", "value_exact"
            )
            original = active.filter(pl.col("origin") == "official_original_token").drop("origin")
            copied = active.filter(pl.col("origin") == "silver_float_copy").drop("origin")
            comparison = original.join(copied, on=keys, how="inner", validate="1:1")
            result[family]["active_original_vs_silver"] = (
                comparison.select(
                    pl.len().alias("paired_rows"),
                    pl.col("value")
                    .eq_missing(pl.col("value_right"))
                    .sum()
                    .alias("same_numeric_or_both_null"),
                    pl.col("value_exact")
                    .eq_missing(pl.col("value_exact_right"))
                    .sum()
                    .alias("same_exact_text"),
                )
                .collect(engine="streaming")
                .to_dicts()[0]
            )
    result["retention_decision"] = (
        "Keep all logical rows/editions; equal numbers do not erase source evidence. "
        "Sparse missing-ratio encoding deferred: "
        "would require a new complete reconstruction contract."
    )
    return result


def sample_artifacts(destination: Path, per_group=8):
    manifest = verify_current(destination)
    directory = destination / "releases" / manifest["fingerprint"]
    rows, inventory = defaultdict(list), {}
    for aid, item in enumerate(manifest["outputs"], 1):
        name = dataset_name(item["path"])
        source = directory / item["path"]
        parquet = pq.ParquetFile(source)
        stats = inventory.setdefault(
            name, {"rows": 0, "parquet_bytes": 0, "uncompressed_column_bytes": 0, "files": 0}
        )
        stats["rows"] += item["rows"]
        stats["parquet_bytes"] += source.stat().st_size
        stats["files"] += 1
        stats["uncompressed_column_bytes"] += sum(
            parquet.metadata.row_group(i).total_byte_size for i in range(parquet.num_row_groups)
        )
        groups = sorted({0, parquet.num_row_groups // 2, parquet.num_row_groups - 1})
        for group in groups:
            if group < 0 or group >= parquet.num_row_groups:
                continue
            # iter_batches avoids materializing a wide row group for a small sample.
            batch = next(parquet.iter_batches(batch_size=per_group, row_groups=[group]), None)
            if batch is None:
                continue
            offset = sum(parquet.metadata.row_group(i).num_rows for i in range(group))
            for index, row in enumerate(batch.to_pylist()):
                row.update(
                    release_id=manifest["fingerprint"],
                    artifact_path=item["path"],
                    artifact_row=offset + index,
                    release_key=1,
                    artifact_id=aid,
                )
                rows[name].append(row)
    return manifest, rows, inventory


def measure_storage(engine, destination: Path):
    manifest, samples, inventory = sample_artifacts(destination)
    results = []
    with engine.connect() as c:
        transaction = c.begin()
        try:
            if c.scalar(text("SELECT current_database()")) != "observatorio_local":
                raise ValueError("Storage measurement requires observatorio_local")
            c.execute(text("SET LOCAL statement_timeout='30s'"))
            c.execute(text("SET LOCAL lock_timeout='2s'"))
            for name in sorted(inventory):
                result = {"dataset": name, **inventory[name], "sample_rows": len(samples[name])}
                for layout in ("before", "normalized"):
                    definition = CONTRACT["tables"][name]
                    if layout == "before":
                        key = {"release_id", *definition["key"]}
                        columns = [
                            Column("release_id", Text, primary_key=True),
                            Column("artifact_path", Text, primary_key="artifact_path" in key),
                            Column("artifact_row", BigInteger, primary_key="artifact_row" in key),
                        ]
                        for field in definition["fields"]:
                            typ = BigInteger() if field["type"] == "integer" else column_type(field)
                            columns.append(
                                Column(field["name"], typ, primary_key=field["name"] in key)
                            )
                    else:
                        columns = [
                            Column(col.name, col.type, primary_key=col.primary_key)
                            for col in tables[name].columns
                        ]
                    table = Table(
                        "storage_" + layout + "_" + name,
                        MetaData(),
                        *columns,
                        prefixes=["TEMPORARY"],
                    )
                    c.exec_driver_sql(str(CreateTable(table).compile(dialect=postgresql.dialect())))
                    copy_rows(c, table, [samples[name]], schema="pg_temp")
                    # Tuple/key bytes are measured; page fill is estimated separately.
                    key_fields = ",".join(
                        't."' + col.name + '"' for col in table.primary_key.columns
                    )
                    measured = (
                        c.execute(
                            text(
                                "SELECT avg(pg_column_size(t))::float8 tuple_bytes, "
                                "avg(pg_column_size(ROW(" + key_fields + ")))::float8 key_bytes, "
                                'max(pg_column_size(t)) maximum_tuple_bytes FROM pg_temp."'
                                + table.name
                                + '" t'
                            )
                        )
                        .mappings()
                        .one()
                    )
                    size = (
                        c.execute(
                            text(
                                "SELECT pg_relation_size(:name) heap, "
                                "pg_indexes_size(:name) indexes, "
                                "pg_total_relation_size(:name) total"
                            ),
                            {"name": "pg_temp." + table.name},
                        )
                        .mappings()
                        .one()
                    )
                    count = max(len(samples[name]), 1)
                    # B-tree small-sample root/metapage overhead is not multiplied as per-row cost.
                    index_per_row = max(
                        max(0, size["indexes"] - 16384) / count,
                        max(16, (measured["key_bytes"] or 0) - 12) / 0.70,
                    )
                    heap_estimate = int((measured["tuple_bytes"] or 0) * result["rows"] * 1.20)
                    index_estimate = int(index_per_row * result["rows"] * 1.20)
                    result[layout] = {
                        "measured_sample": {**dict(measured), **dict(size)},
                        "estimated_heap_bytes": heap_estimate,
                        "estimated_index_bytes": index_estimate,
                    }
                results.append(result)
            settings = dict(
                c.execute(
                    text(
                        "SELECT name,setting FROM pg_settings WHERE name IN "
                        "('max_wal_size','wal_compression','full_page_writes')"
                    )
                ).all()
            )
        finally:
            transaction.rollback()
        assert c.scalar(text("SELECT to_regclass('pg_temp.storage_before_empresa')::text")) is None
        c.rollback()
    totals = {}
    for layout in ("before", "normalized"):
        totals[layout] = {
            "heap_bytes": sum(r[layout]["estimated_heap_bytes"] for r in results),
            "index_bytes": sum(r[layout]["estimated_index_bytes"] for r in results),
        }
    normalized = sum(totals["normalized"].values())
    # Retained WAL is not total generated WAL; neither is measured by unlogged TEMP writes.
    wal_reserve = max(2 * int(settings["max_wal_size"]) * 1024**2, 2 * 1024**3)
    return {
        "status": "sample_measured_population_estimated_rolled_back",
        "fingerprint": manifest["fingerprint"],
        "tables": results,
        "totals": totals,
        "layout_signature": layout_signature(),
        "estimated_database_free_bytes": int(normalized * 1.35) + wal_reserve + 1024**3,
        "estimated_cumulative_wal_range_bytes": [normalized, normalized * 3],
        "estimated_retained_wal_reserve_bytes": wal_reserve,
        "settings": settings,
        "method": (
            "up to 8 rows from first/middle/last row groups per artifact; biased bounded sample; "
            "20% page/index margin + 35% population uncertainty; WAL is estimated, not measured"
        ),
        "migration_0016_executed": False,
        "production_rows_loaded": 0,
        "logical_redundancy": logical_redundancy(
            destination / "releases" / manifest["fingerprint"]
        ),
    }
