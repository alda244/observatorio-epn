"""0027 tested on isolated rollback-only schemas, never on live Airflow objects.

Legacy fixture reflects the real 60-table structure only (including FK/indexes),
then uses two authored metadata rows. No Airflow run, connection secret or history is copied.
"""

import os
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from etl.bd.airflow_layout_v1 import LAYOUT, associated, inventory, move_airflow, quote
from etl.config import database_url


@pytest.fixture
def isolated():
    if os.getenv("AIRFLOW_LAYOUT_SQL_TESTS") != "1":
        pytest.skip("Opt-in isolated transactional schemas; never move live Airflow metadata")
    engine = create_engine(database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as c:
            outer = c.begin()
            try:
                c.execute(text("SET LOCAL search_path=pg_catalog"))
                suffix = uuid4().hex
                source, target = "test_airflow_from_" + suffix, "test_airflow_to_" + suffix
                c.execute(text(f"CREATE SCHEMA {quote(source)}"))
                yield c, source, target
            finally:
                outer.rollback()
    finally:
        engine.dispose()


def clone_structure(c, source):
    live = "airflow" if inventory(c, "airflow")["table_count"] else "public"
    original = inventory(c, live)
    if original["table_count"] != 60:
        pytest.skip("Existing-runtime structural fixture requires the reviewed Airflow tables")
    for name in LAYOUT["tables"]:
        c.execute(
            text(f"""CREATE TABLE {quote(source)}.{quote(name)}
            (LIKE {quote(live)}.{quote(name)} INCLUDING DEFAULTS INCLUDING CONSTRAINTS
             INCLUDING INDEXES INCLUDING STORAGE)""")
        )
    owned = (
        c.execute(
            text("""SELECT s.relname AS sequence_name,t.relname AS table_name,
        a.attname,q.seqtypid,q.seqstart,q.seqincrement,q.seqmin,q.seqmax,q.seqcache,q.seqcycle
        FROM pg_class s JOIN pg_sequence q ON q.seqrelid=s.oid
        JOIN pg_depend d ON d.classid='pg_class'::regclass AND d.objid=s.oid
            AND d.deptype IN ('a','i')
        JOIN pg_class t ON t.oid=d.refobjid
        JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=d.refobjsubid
        WHERE s.relnamespace=to_regnamespace(:live) AND s.relname=ANY(:names)"""),
            {"live": live, "names": LAYOUT["sequences"]},
        )
        .mappings()
        .all()
    )
    assert len(owned) == 18
    for r in owned:
        seq = quote(source) + "." + quote(r["sequence_name"])
        table = quote(source) + "." + quote(r["table_name"])
        kind = "integer" if r["seqtypid"] == 23 else "bigint"
        cycle = "CYCLE" if r["seqcycle"] else "NO CYCLE"
        c.execute(
            text(f"""CREATE SEQUENCE {seq} AS {kind} START {r["seqstart"]}
            INCREMENT {r["seqincrement"]} MINVALUE {r["seqmin"]} MAXVALUE {r["seqmax"]}
            CACHE {r["seqcache"]} {cycle} OWNED BY {table}.{quote(r["attname"])}""")
        )
        c.execute(
            text(
                f"ALTER TABLE {table} ALTER COLUMN {quote(r['attname'])} "
                f"SET DEFAULT nextval('{seq}'::regclass)"
            )
        )
    fks = c.execute(
        text("""SELECT t.relname,k.conname,pg_get_constraintdef(k.oid,true) definition
        FROM pg_constraint k JOIN pg_class t ON t.oid=k.conrelid
        WHERE k.contype='f' AND t.relnamespace=to_regnamespace(:live)
          AND t.relname=ANY(:names) ORDER BY k.oid"""),
        {"live": live, "names": LAYOUT["tables"]},
    ).mappings()
    for r in fks:
        definition = r["definition"].replace(live + ".", quote(source) + ".")
        c.execute(
            text(
                f"ALTER TABLE {quote(source)}.{quote(r['relname'])} "
                f"ADD CONSTRAINT {quote(r['conname'])} {definition}"
            )
        )
    c.execute(
        text(f"INSERT INTO {quote(source)}.alembic_version VALUES(:v)"),
        {"v": LAYOUT["alembic_revision"]},
    )
    c.execute(
        text(
            f"INSERT INTO {quote(source)}.log(dttm,event) VALUES(now(),'schema_transition_fixture')"
        )
    )
    c.execute(
        text("SELECT setval(CAST(:name AS regclass),701,true)"), {"name": source + ".asset_id_seq"}
    )


def run_revision(c, source, target):
    """Actual Alembic 0026->0027, with only schema names/session gate redirected."""
    c.execute(
        text(
            f"CREATE TABLE {quote(source)}.etl_alembic_version(version_num varchar(32) PRIMARY KEY)"
        )
    )
    c.execute(
        text(f"INSERT INTO {quote(source)}.etl_alembic_version VALUES('0026_business_identity')")
    )
    result = {}

    def redirected(bind, *, approved):
        result.update(
            move_airflow(
                bind, source=source, target=target, approved=approved, check_sessions=False
            )
        )
        return result

    scripts = ScriptDirectory.from_config(Config(str(Path(__file__).parents[1] / "alembic.ini")))
    ctx = MigrationContext.configure(
        c,
        opts={
            "version_table": "etl_alembic_version",
            "version_table_schema": source,
            "fn": lambda heads, _: scripts._upgrade_revs("0027_airflow_layout", heads),
        },
    )
    with (
        Operations.context(ctx),
        patch("etl.bd.airflow_layout_v1.move_airflow", redirected),
        patch("alembic.context.is_offline_mode", return_value=False),
        patch(
            "alembic.context.get_x_argument", return_value={"approve_airflow_schema_move": "true"}
        ),
    ):
        ctx.run_migrations()
    assert (
        c.scalar(text(f"SELECT version_num FROM {quote(source)}.etl_alembic_version"))
        == "0027_airflow_layout"
    )
    return result


def test_existing_structure_moves_without_copy_or_oid_changes(isolated):
    c, source, target = isolated
    clone_structure(c, source)
    # A business table and an existing parsed view must stay in their original schema.
    c.execute(text(f"CREATE TABLE {quote(source)}.business_sentinel(id integer PRIMARY KEY)"))
    c.execute(
        text(f"CREATE VIEW {quote(source)}.business_log AS SELECT event FROM {quote(source)}.log")
    )
    before = inventory(c, source)
    snapshot = associated(c, before["tables"], before["sequences"])
    result = run_revision(c, source, target)
    assert result["tables"] == 60 and result["sequences"] == 18
    assert result["indexes"] == len(snapshot["indexes"])
    assert result["constraints"] == len(snapshot["constraints"])
    assert result["rows_verified"] == 2
    assert (
        c.scalar(text(f"SELECT event FROM {quote(source)}.business_log"))
        == "schema_transition_fixture"
    )
    assert c.scalar(text(f"SELECT last_value FROM {quote(target)}.asset_id_seq")) == 701
    assert {r["oid"] for r in inventory(c, target)["tables"]} == {
        r["oid"] for r in before["tables"]
    }
    assert (
        move_airflow(c, source=source, target=target, approved=True, check_sessions=False)["status"]
        == "airflow_already_isolated"
    )


def test_fresh_schema_initialization_does_not_create_tables_or_databases(isolated):
    c, source, target = isolated
    result = run_revision(c, source, target)
    assert result["status"] == "airflow_schema_ready_for_initialization"
    assert inventory(c, target)["table_count"] == 0


def test_move_requires_approval_and_refuses_target_collision(isolated):
    c, source, target = isolated
    clone_structure(c, source)
    with pytest.raises(ValueError, match="Manual approval required"):
        move_airflow(c, source=source, target=target, check_sessions=False)
    c.execute(text(f"CREATE SCHEMA {quote(target)}"))
    c.execute(text(f"CREATE TABLE {quote(target)}.dag(id integer)"))
    with pytest.raises(ValueError, match="collisions"):
        move_airflow(c, source=source, target=target, approved=True, check_sessions=False)
    assert inventory(c, source)["table_count"] == 60
