"""Lossless, bounded evidence for the approved local model transition.

Versioned migration support: keep this file immutable once 0022 is applied.
Only legacy metadata/fixtures are exported, never Gold or the financial history.
"""

import hashlib
import json
from pathlib import Path

from sqlalchemy import text

from etl.bd.airflow_layout_v1 import LAYOUT

UNUSED = (
    "staging_history_trial_measure",
    "staging_history_trial_observation",
    "staging_history_trial_batch",
    "staging_history_silver",
    "staging_history_load",
    "control_financial_variable",
    "control_financial_contract",
    "control_financial_preparation",
    "core_ciiu_correspondence",
    "core_ciiu_code",
    "core_ciiu_catalog",
    "core_identifier",
    "core_observation",
    "core_company",
    "core_reference_item",
    "core_batch",
    "control_pipeline_attempt",
    "control_pipeline_checkpoint",
    "control_pipeline_observation",
    "control_pipeline_job",
)
PUBLICATION = (
    "serving_record",
    "serving_release_index",
    "publication_active",
    "publication_release_input",
    "publication_product",
    "publication_build",
    "publication_gold_activation",
)
CONTROL = (
    "staging_financial_silver",
    "staging_financial_load",
    "control_watermark_history",
    "control_watermark",
    "control_quality_result",
    "control_quarantine",
    "control_execution",
    "control_manifest",
    "control_edition",
    "control_dataset",
    "control_source",
)
PRESERVED = (
    "publication_release",
    "publication_distribution",
    "publication_event",
    "control_resource",
)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def table_evidence(c, name):
    if name not in UNUSED + PUBLICATION + CONTROL + PRESERVED:
        raise ValueError("Unregistered retirement relation")
    if not c.scalar(text("SELECT to_regclass(:name)"), {"name": "public." + name}):
        return None
    columns = [
        list(r)
        for r in c.execute(
            text("""SELECT attname,format_type(atttypid,atttypmod),
        attnotnull FROM pg_attribute WHERE attrelid=to_regclass(:name)
        AND attnum>0 AND NOT attisdropped ORDER BY attnum"""),
            {"name": "public." + name},
        )
    ]
    # Keep JSON text, not decoded floats: NUMERIC tokens/scales remain exact.
    rows = sorted(c.scalars(text(f"SELECT row_to_json(t)::text FROM public.{name} t")))
    return {"columns": columns, "rows": rows, "sha256": digest([columns, rows])}


def prepare_evidence(engine, path):
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise ValueError("Evidence exists; never overwrite the pre-migration snapshot")
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        c.execute(text("SET LOCAL timezone='UTC'"))
        c.execute(text("SET LOCAL statement_timeout='10s'"))
        if c.scalar(text("SELECT current_database()")) != "observatorio_local":
            raise ValueError("Expected observatorio_local")
        tables = {
            name: table_evidence(c, name) for name in UNUSED + PUBLICATION + CONTROL + PRESERVED
        }
        if any(v is None for v in tables.values()):
            raise ValueError("Prepare the original snapshot before any retirement block")
        gold = {
            name: sorted(c.scalars(text(f"SELECT row_to_json(t)::text FROM public.{name} t")))
            for name in ("gold_release", "gold_artifact")
        }
        airflow = [
            list(r)
            for r in c.execute(
                text("""SELECT relname,oid,relowner,relacl::text
            FROM pg_class WHERE relnamespace IN (
                to_regnamespace('public'),to_regnamespace('airflow')) AND relkind='r'
            AND relname=ANY(:names) ORDER BY relname"""),
                {"names": LAYOUT["tables"]},
            )
        ]
        payload = {
            "version": 1,
            "database": "observatorio_local",
            "tables": tables,
            "gold_metadata": gold,
            "airflow_relations": airflow,
        }
        payload["sha256"] = digest(payload)
    body = json.dumps(payload, ensure_ascii=False, indent=2).encode()
    if len(body) > 16 * 1024 * 1024:
        raise ValueError("Unexpected metadata volume; no snapshot written")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        out.write(body)
    path.chmod(0o600)
    return {
        "path": str(path.resolve()),
        "sha256": payload["sha256"],
        "tables": len(tables),
        "bytes": len(body),
    }


def retirement_gate(c, names, arguments):
    c.execute(text("SET LOCAL lock_timeout='3s'"))
    c.execute(text("SET LOCAL statement_timeout='20s'"))
    c.execute(text("SET LOCAL timezone='UTC'"))
    if c.scalar(text("SELECT current_database()")) != "observatorio_local":
        raise ValueError("Expected observatorio_local")
    if c.scalar(text("SELECT current_user")) != "postgres":
        raise ValueError("Expected postgres")
    for name in names:
        c.execute(text(f"LOCK TABLE public.{name} IN SHARE MODE"))
    populated = any(c.scalar(text(f"SELECT EXISTS(SELECT 1 FROM public.{n})")) for n in names)
    populated = populated or c.scalar(text("SELECT EXISTS(SELECT 1 FROM public.gold_release)"))
    populated = populated or c.scalar(
        text("SELECT EXISTS(SELECT 1 FROM public.publication_release)")
    )
    if not populated:
        return  # Fresh installation has no evidence to archive.
    if arguments.get("approve_model_retirement") != "true":
        raise ValueError("Specific manual retirement approval is required")
    path = Path(arguments.get("retirement_evidence", ""))
    if not path.is_file() or path.is_symlink():
        raise ValueError("A regular pre-migration evidence file is required")
    archive = json.loads(path.read_text())
    expected = archive.pop("sha256")
    if digest(archive) != expected or arguments.get("retirement_digest") != expected:
        raise ValueError("Retirement evidence digest mismatch")
    for name in names:
        if table_evidence(c, name) != archive["tables"][name]:
            raise ValueError("Legacy data changed after evidence: " + name)
    return archive


def drop_tables(c, names):
    for name in names:
        c.execute(text(f"DROP TABLE public.{name} RESTRICT"))
