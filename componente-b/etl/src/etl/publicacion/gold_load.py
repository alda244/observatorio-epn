"""Transactional COPY adapter, prepared for review; never runs migrations.

Not connected to orchestration or the legacy loader. Calling this function is a
real database write and requires approval of the migration/load phase.
"""

import json
import shutil
import time
from pathlib import Path

from psycopg import sql
from sqlalchemy import func, insert, select, text, update

from etl.bd.connection import require_local_postgres
from etl.common import log
from etl.publicacion.gold import dataset_name, integration_plan, iter_artifact_batches
from etl.publicacion.gold_audit import audit_semantics
from etl.publicacion.gold_monitor import LoadGuard
from etl.publicacion.gold_schema import artifact, metadata, release, tables


def copy_rows(connection, table, batches, *, schema="public", guard=None):
    """Shared native COPY implementation, also used by transaction-isolated probes."""
    columns = [column.name for column in table.columns]
    statement = sql.SQL("COPY {}.{} ({}) FROM STDIN").format(
        sql.Identifier(schema),
        sql.Identifier(table.name),
        sql.SQL(",").join(map(sql.Identifier, columns)),
    )
    with connection.connection.driver_connection.cursor() as cursor, cursor.copy(statement) as copy:
        sent, last_log = 0, time.monotonic()
        for batch in batches:
            if guard is not None:
                guard.check()
            for row in batch:
                copy.write_row([row.get(column) for column in columns])
            sent += len(batch)
            if guard is not None:
                free = guard.check()
                if time.monotonic() - last_log >= 5:
                    log.info(
                        "COPY %s: %s filas enviadas, %s bytes libres; sin commit",
                        table.name,
                        sent,
                        free,
                    )
                    last_log = time.monotonic()


def reuse_existing(connection, fingerprint, plan):
    existing = (
        connection.execute(select(release).where(release.c.release_id == fingerprint))
        .mappings()
        .one_or_none()
    )
    if not existing:
        return False
    if (
        existing["manifest_sha256"] != plan["manifest_sha256"]
        or existing["integration_state"] != "validated"
    ):
        raise ValueError("Existing release is incomplete or has another manifest")
    validate_counts(connection, fingerprint, plan)
    return True


def validate_counts(connection, fingerprint: str, plan: dict) -> None:
    key = connection.scalar(
        select(release.c.release_key).where(release.c.release_id == fingerprint)
    )
    for name, expected in plan["tables"].items():
        table = tables[name]
        actual = connection.scalar(
            select(func.count()).select_from(table).where(table.c.release_key == key)
        )
        if actual != expected:
            raise ValueError(f"Relational count differs: {name}: {actual} != {expected}")
    actual = connection.scalar(
        select(func.count()).select_from(artifact).where(artifact.c.release_key == key)
    )
    if actual != plan["artifacts"]:
        raise ValueError("Artifact count differs")


def load_gold(
    engine,
    destination: Path,
    fingerprint: str,
    *,
    available_bytes: int,
    measurement: Path | None = None,
    capacity_path: Path | None = None,
) -> dict:
    """One transaction, serialized per release, lossless COPY and immutable completion.

    The operator must provision the plan's database/WAL space before calling.
    A failed transaction cannot expose a partially validated release.
    """
    started = time.monotonic()
    plan = (
        integration_plan(destination, fingerprint, measurement)
        if measurement is not None
        else integration_plan(destination, fingerprint)
    )
    directory = destination / "releases" / fingerprint
    capacity_path = capacity_path or destination
    with engine.begin() as connection:
        if connection.scalar(text("SELECT current_database()")) != "observatorio_local":
            raise ValueError("Only observatorio_local is an approved business database")
        require_local_postgres(connection)
        connection.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": "local-gold:" + fingerprint},
        )
        if reuse_existing(connection, fingerprint, plan):
            return {
                "status": "validated_relational_gold",
                "reused": True,
                "fingerprint": fingerprint,
            }
        if available_bytes < plan["estimated_database_free_bytes"]:
            raise ValueError("Provision database/index/WAL space reported by plan-integracion-gold")
        if shutil.disk_usage(capacity_path).free < plan["estimated_database_free_bytes"]:
            raise ValueError("Live free space is below the technical storage reserve")
        audit_semantics(destination, fingerprint)
        manifest = json.loads((directory / "manifest.json").read_text())
        key = connection.scalar(
            insert(release).returning(release.c.release_key),
            {
                "release_id": fingerprint,
                "manifest_sha256": plan["manifest_sha256"],
                "rule_version": manifest["rule_version"],
                "manifest": manifest,
                "integration_state": "loading",
            },
        )
        artifact_rows = connection.execute(
            insert(artifact).returning(artifact.c.artifact_id, artifact.c.artifact_path),
            [
                {
                    "release_key": key,
                    "artifact_path": item["path"],
                    "sha256": item["sha256"],
                    "row_count": item["rows"],
                    "dataset": dataset_name(item["path"]),
                }
                for item in manifest["outputs"]
            ],
        ).all()
        artifact_keys = {row.artifact_path: row.artifact_id for row in artifact_rows}
        with LoadGuard(capacity_path, connection.connection.driver_connection) as guard:
            for table in metadata.sorted_tables:
                if table not in tables.values():
                    continue
                kind = connection.scalar(
                    text("SELECT relkind FROM pg_class WHERE oid=to_regclass(:name)"),
                    {"name": "public." + table.name},
                )
                if kind == "v":
                    from etl.publicacion.gold_schema import STORAGE_CONTRACT

                    if (
                        table.name.removeprefix("gold_")
                        not in STORAGE_CONTRACT["derived_relations"]
                    ):
                        raise ValueError("Unexpected virtual load target: " + table.name)
                    continue
                for item in manifest["outputs"]:
                    if tables[dataset_name(item["path"])] is not table:
                        continue
                    log.info("COPY %s: %s (%s filas)", table.name, item["path"], item["rows"])

                    def batches(item=item):
                        for batch in iter_artifact_batches(directory, item, fingerprint):
                            for row in batch:
                                row.pop("release_id")
                                row.pop("artifact_path")
                                row.update(release_key=key, artifact_id=artifact_keys[item["path"]])
                            yield batch

                    copy_rows(connection, table, batches(), guard=guard)
            validate_counts(connection, fingerprint, plan)
            connection.execute(
                update(release)
                .where(release.c.release_id == fingerprint)
                .values(integration_state="validated")
            )
            guard.check()

    return {
        "status": "validated_relational_gold",
        "reused": False,
        "fingerprint": fingerprint,
        "tables": plan["tables"],
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "minimum_observed_free_bytes": guard.minimum_observed,
    }
