"""Read-only relational gates and bounded exact comparisons against sealed Gold."""

import json
import math
from pathlib import Path

from sqlalchemy import select, text, tuple_
from sqlalchemy.dialects import postgresql

from etl.common import log
from etl.publicacion.gold import dataset_name, integration_plan, iter_artifact_batches
from etl.publicacion.gold_load import reuse_existing
from etl.publicacion.gold_schema import STORAGE_CONTRACT, artifact, metadata, release, tables


def equal_value(left, right):
    if (
        isinstance(left, float)
        and isinstance(right, float)
        and math.isnan(left)
        and math.isnan(right)
    ):
        return True
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            equal_value(a, b) for a, b in zip(left, right, strict=True)
        )
    return left == right


def compare_batch(expected_rows, actual_rows, columns, keys):
    expected = {tuple(row[k] for k in keys): row for row in expected_rows}
    actual = {tuple(row[k] for k in keys): row for row in actual_rows}
    if (
        len(expected) != len(expected_rows)
        or len(actual) != len(actual_rows)
        or expected.keys() != actual.keys()
    ):
        raise ValueError("Relational batch keys differ from Gold")
    for key, row in expected.items():
        if any(not equal_value(row[col], actual[key][col]) for col in columns):
            raise ValueError("Relational value/token/alert/lineage differs from Gold")


def verify_layout(c):
    actual = {
        (r["table_name"], r["column_name"]): r
        for r in c.execute(
            text("""SELECT t.relname AS table_name, a.attname AS column_name,
                   format_type(a.atttypid,a.atttypmod) AS type,
                   a.attnotnull AS required, t.relkind AS kind
            FROM pg_attribute a JOIN pg_class t ON t.oid=a.attrelid
            JOIN pg_namespace n ON n.oid=t.relnamespace
            WHERE n.nspname='public' AND t.relkind IN ('r','v')
              AND starts_with(t.relname,'gold_')
              AND a.attnum>0 AND NOT a.attisdropped""")
        ).mappings()
        if r["table_name"] not in STORAGE_CONTRACT["derived_relations"].values()
    }
    expected = {(t.name, col.name): col for t in metadata.tables.values() for col in t.columns}
    if actual.keys() != expected.keys():
        raise ValueError("Relational schema columns differ")
    for key, col in expected.items():
        typ = str(col.type.compile(dialect=postgresql.dialect())).lower().replace(" ", "")
        virtual = actual[key]["kind"] == "v"
        if virtual and key[0].removeprefix("gold_") not in STORAGE_CONTRACT["derived_relations"]:
            raise ValueError("Unexpected virtual Gold relation: " + key[0])
        if actual[key]["type"].lower().replace(" ", "") != typ or (
            not virtual and actual[key]["required"] != (not col.nullable)
        ):
            raise ValueError("Relational type/nullability differs: " + str(key))
    for table in metadata.tables.values():
        if actual[(table.name, "release_key")]["kind"] != "v":
            continue
        # Views have no catalog NOT NULL constraint; verify the content explicitly.
        nulls = " OR ".join(f"{col.name} IS NULL" for col in table.c if not col.nullable)
        if c.scalar(text(f"SELECT EXISTS(SELECT 1 FROM public.{table.name} WHERE {nulls})")):
            raise ValueError("Derived Gold relation contains required NULL: " + table.name)
    if c.scalar(
        text("""SELECT count(*) FROM pg_constraint c
        WHERE c.connamespace='public'::regnamespace AND NOT c.convalidated
          AND c.conrelid IN (SELECT oid FROM pg_class
              WHERE relnamespace='public'::regnamespace AND starts_with(relname,'gold_'))""")
    ):
        raise ValueError("Unvalidated Gold constraint")
    if c.scalar(
        text("""SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
        WHERE c.relnamespace='public'::regnamespace AND starts_with(c.relname,'gold_')
          AND t.tgenabled<>'O'""")
    ):
        raise ValueError("Disabled Gold trigger")
    return sum(actual[(t.name, "release_key")]["kind"] == "r" for t in metadata.tables.values())


def verify_database(engine, destination: Path, fingerprint: str, *, complete=False):
    plan = integration_plan(destination, fingerprint)
    directory = destination / "releases" / fingerprint
    manifest = json.loads((directory / "manifest.json").read_text())
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        if c.scalar(text("SELECT current_database()")) != "observatorio_local":
            raise ValueError("Expected observatorio_local")
        head = c.scalar(text("SELECT version_num FROM public.etl_alembic_version"))
        if not c.scalar(text("SELECT to_regclass('public.gold_release') IS NOT NULL")):
            raise ValueError("Gold schema migration is required")
        layout_tables = verify_layout(c)
        if not c.scalar(select(release.c.release_key).where(release.c.release_id == fingerprint)):
            return {
                "status": "waiting_for_load",
                "migration": head,
                "layout_tables": layout_tables,
                "fingerprint": fingerprint,
                "rows_validated": 0,
            }
        if not reuse_existing(c, fingerprint, plan):
            raise ValueError("Missing release")
        stored = (
            c.execute(select(release).where(release.c.release_id == fingerprint)).mappings().one()
        )
        if stored["manifest"] != manifest:
            raise ValueError("Stored manifest differs from sealed Gold")
        resources = {
            r["artifact_path"]: dict(r)
            for r in c.execute(
                select(artifact).where(artifact.c.release_key == stored["release_key"])
            ).mappings()
        }
        compared = 0
        for item in manifest["outputs"]:
            ref = resources[item["path"]]
            name = dataset_name(item["path"])
            if (
                ref["sha256"] != item["sha256"]
                or ref["row_count"] != item["rows"]
                or ref["dataset"] != name
            ):
                raise ValueError("Stored artifact provenance differs")
            if not complete:
                continue
            table = tables[name]
            keys = [col.name for col in table.primary_key if col.name != "release_key"]
            columns = list(table.c.keys())
            log.info("Verificación exacta SQL/Parquet: %s", item["path"])
            for batch in iter_artifact_batches(directory, item, fingerprint, batch_size=1000):
                for row in batch:
                    row.pop("release_id")
                    row.pop("artifact_path")
                    row.update(release_key=stored["release_key"], artifact_id=ref["artifact_id"])
                query = select(table).where(
                    table.c.release_key == stored["release_key"],
                    tuple_(*[table.c[k] for k in keys]).in_(
                        [tuple(row[k] for k in keys) for row in batch]
                    ),
                )
                actual = list(c.execute(query).mappings())
                compare_batch(batch, actual, columns, keys)
                compared += len(batch)
    return {
        "status": "validated_relational_gold_exact"
        if complete
        else "validated_relational_gold_counts",
        "fingerprint": fingerprint,
        "tables": plan["tables"],
        "artifacts": plan["artifacts"],
        "rows": sum(plan["tables"].values()),
        "rows_compared": compared,
        "layout_tables": layout_tables,
    }
