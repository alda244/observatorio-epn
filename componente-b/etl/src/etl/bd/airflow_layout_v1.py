"""Airflow's reviewed layout: move storage by OID, never COPY or rebuild it.

Versioned 0027 support; freeze after application. Only the manifest's Airflow
relations and their automatically attached objects may move. Business data stays public.
"""

import json
from importlib.resources import files

from sqlalchemy import text

from etl.bd.connection import require_local_postgres

LAYOUT = json.loads(
    files("etl.contracts").joinpath("definitions/airflow_layout_v1.json").read_text()
)


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def relations(c, schema):
    return [
        dict(r)
        for r in c.execute(
            text("""SELECT oid,relname,relkind,relowner,
        relacl::text AS acl,relfilenode,reltoastrelid,reltype
        FROM pg_class WHERE relnamespace=to_regnamespace(:schema) ORDER BY oid"""),
            {"schema": schema},
        ).mappings()
    ]


def inventory(c, schema):
    available = relations(c, schema)
    tables = [r for r in available if r["relname"] in LAYOUT["tables"] and r["relkind"] == "r"]
    sequences = [
        r for r in available if r["relname"] in LAYOUT["sequences"] and r["relkind"] == "S"
    ]
    return dict(
        schema=schema,
        tables=tables,
        sequences=sequences,
        table_count=len(tables),
        sequence_count=len(sequences),
    )


def fingerprints(c, schema, tables):
    """Hash metadata inside PostgreSQL; no connection/password/XCom contents leave it."""
    return {
        r["relname"]: dict(
            c.execute(
                text(f"""SELECT count(*) AS rows,
        encode(sha256(convert_to(coalesce(string_agg(h,'' ORDER BY h),''),'UTF8')),'hex') AS sha256
        FROM (SELECT encode(sha256(convert_to(row_to_json(t)::text,'UTF8')),'hex') AS h
              FROM {quote(schema)}.{quote(r["relname"])} t) s""")
            )
            .mappings()
            .one()
        )
        for r in tables
    }


def associated(c, tables, sequences):
    ids = [r["oid"] for r in tables]
    index_ids = list(
        c.scalars(text("SELECT indexrelid FROM pg_index WHERE indrelid=ANY(:ids)"), {"ids": ids})
    )
    toast_ids = [r["reltoastrelid"] for r in tables if r["reltoastrelid"]]
    toast_index_ids = list(
        c.scalars(
            text("SELECT indexrelid FROM pg_index WHERE indrelid=ANY(:ids)"), {"ids": toast_ids}
        )
    )
    relation_ids = ids + [r["oid"] for r in sequences] + index_ids + toast_ids + toast_index_ids
    records = [
        dict(r)
        for r in c.execute(
            text("""SELECT oid,relname,relkind,relowner,
        relacl::text AS acl,relfilenode,reltoastrelid,reltype,relnamespace
        FROM pg_class WHERE oid=ANY(:ids) ORDER BY oid"""),
            {"ids": relation_ids},
        ).mappings()
    ]
    moving = set(ids + [r["oid"] for r in sequences] + index_ids)
    types = [
        list(r)
        for r in c.execute(
            text("""SELECT oid,typname,typowner,typacl::text,
        typrelid,typelem,typarray,typnamespace FROM pg_type
        WHERE typrelid=ANY(:ids) OR typelem=ANY(SELECT reltype FROM pg_class WHERE oid=ANY(:ids))
        ORDER BY oid"""),
            {"ids": ids},
        )
    ]
    constraints = [
        list(r)
        for r in c.execute(
            text("""SELECT oid,conname,contype,conrelid,
        confrelid,conkey,confkey,conbin::text,convalidated,condeferrable,condeferred,
        connamespace FROM pg_constraint WHERE conrelid=ANY(:ids) ORDER BY oid"""),
            {"ids": ids},
        )
    ]
    defaults = [
        list(r)
        for r in c.execute(
            text("""SELECT oid,adrelid,adnum,adbin::text
        FROM pg_attrdef WHERE adrelid=ANY(:ids) ORDER BY oid"""),
            {"ids": ids},
        )
    ]
    triggers = [
        list(r)
        for r in c.execute(
            text("""SELECT oid,tgrelid,tgfoid,tgname,tgenabled,
        tgisinternal,tgconstraint,tgdeferrable,tginitdeferred,tgtype,tgattr,tgargs
        FROM pg_trigger WHERE tgrelid=ANY(:ids) ORDER BY oid"""),
            {"ids": ids},
        )
    ]
    indexes = [
        list(r)
        for r in c.execute(
            text("""SELECT indexrelid,indrelid,indisunique,
        indisprimary,indisvalid,indisready,indkey,indclass,indcollation,indoption,
        indexprs::text,indpred::text FROM pg_index WHERE indrelid=ANY(:ids) ORDER BY indexrelid"""),
            {"ids": ids},
        )
    ]
    attributes = [
        list(r)
        for r in c.execute(
            text("""SELECT attrelid,attnum,attname,
        atttypid,atttypmod,attnotnull,attidentity,attgenerated,attacl::text
        FROM pg_attribute WHERE attrelid=ANY(:ids) AND attnum>0 ORDER BY attrelid,attnum"""),
            {"ids": ids},
        )
    ]
    return dict(
        relations=records,
        moving=moving,
        types=types,
        constraints=constraints,
        defaults=defaults,
        triggers=triggers,
        indexes=indexes,
        attributes=attributes,
    )


def assert_reviewed(c, layout):
    if layout["table_count"] != len(LAYOUT["tables"]) or layout["sequence_count"] != len(
        LAYOUT["sequences"]
    ):
        raise ValueError("Expected the reviewed 60 Airflow tables and 18 sequences")
    schema, tables = layout["schema"], layout["tables"]
    ids = [r["oid"] for r in tables]
    versions = list(c.scalars(text(f"SELECT version_num FROM {quote(schema)}.alembic_version")))
    if versions != [LAYOUT["alembic_revision"]]:
        raise ValueError("Airflow version differs from the reviewed pinned runtime")
    for seq in layout["sequences"]:
        if not c.scalar(
            text("""SELECT EXISTS(SELECT 1 FROM pg_depend
            WHERE classid='pg_class'::regclass AND objid=:seq AND refobjid=ANY(:ids)
            AND deptype IN ('a','i'))"""),
            {"seq": seq["oid"], "ids": ids},
        ):
            raise ValueError("Airflow sequence is not owned by an Airflow table")
    unexpected = c.scalar(
        text("""SELECT EXISTS(
        SELECT 1 FROM pg_constraint WHERE contype='f'
          AND ((conrelid=ANY(:ids))<>(confrelid=ANY(:ids))))
        OR EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid=ANY(:ids) AND NOT tgisinternal)
        OR EXISTS(SELECT 1 FROM pg_attribute a JOIN pg_type t ON t.oid=a.atttypid
          WHERE a.attrelid=ANY(:ids) AND a.attnum>0
          AND t.typnamespace=to_regnamespace(:schema))"""),
        {"ids": ids, "schema": schema},
    )
    if unexpected:
        raise ValueError("Unreviewed Airflow type/trigger or cross-component foreign key")
    if c.scalar(
        text("""SELECT EXISTS(SELECT 1 FROM pg_proc
        WHERE pronamespace=to_regnamespace(:schema)
        AND proowner=(SELECT oid FROM pg_roles WHERE rolname='rol_airflow'))"""),
        {"schema": schema},
    ):
        raise ValueError("Unreviewed standalone Airflow routines")
    if c.scalar(
        text("""SELECT count(DISTINCT objid) FROM pg_depend
        JOIN pg_class s ON s.oid=objid AND s.relkind='S'
        WHERE classid='pg_class'::regclass AND refobjid=ANY(:ids)
        AND deptype IN ('a','i')"""),
        {"ids": ids},
    ) != len(LAYOUT["sequences"]):
        raise ValueError("Unexpected owned Airflow sequences")
    if (
        c.scalar(
            text("""SELECT coalesce(sum(pg_total_relation_size(oid)),0)
        FROM pg_class WHERE oid=ANY(:ids)"""),
            {"ids": ids},
        )
        > 64 * 1024**2
    ):
        raise ValueError("Airflow metadata exceeds the reviewed bounded verification budget")


def move_airflow(c, *, source="public", target="airflow", approved=False, check_sessions=True):
    require_local_postgres(c)
    c.execute(text("SET LOCAL lock_timeout='3s'"))
    c.execute(text("SET LOCAL statement_timeout='30s'"))
    c.execute(text("SET LOCAL timezone='UTC'"))
    if check_sessions and c.scalar(
        text("""SELECT count(*) FROM pg_stat_activity
        WHERE datname=current_database() AND pid<>pg_backend_pid()
        AND backend_type='client backend'""")
    ):
        raise ValueError("Stop Airflow/API and close other project database clients before 0027")
    old, new = inventory(c, source), inventory(c, target)
    if not old["table_count"]:
        if new["table_count"]:
            assert_reviewed(c, new)
            return dict(status="airflow_already_isolated", tables=60, sequences=18)
        if relations(c, target):
            raise ValueError("Unexpected objects in the Airflow target schema")
        create_schema(c, target)
        return dict(status="airflow_schema_ready_for_initialization", tables=0, sequences=0)
    if not approved:
        raise ValueError("Manual approval required: approve_airflow_schema_move=true")
    assert_reviewed(c, old)
    if relations(c, target):
        raise ValueError("Airflow target schema has collisions or a partial installation")
    # Lock all metadata before hashing or sequence reads. No backend may keep using public.
    names = ",".join(quote(source) + "." + quote(r["relname"]) for r in old["tables"])
    c.execute(text("LOCK TABLE " + names + " IN ACCESS EXCLUSIVE MODE"))
    before = associated(c, old["tables"], old["sequences"])
    business = [r for r in relations(c, source) if r["oid"] not in before["moving"]]
    hashes = fingerprints(c, source, old["tables"])
    sequence_values = {
        r["oid"]: list(
            c.execute(
                text(f"SELECT last_value,is_called FROM {quote(source)}.{quote(r['relname'])}")
            ).one()
        )
        for r in old["sequences"]
    }
    create_schema(c, target)
    # Preserve schema access for every actual table/column/sequence ACL grantee.
    grantees = c.scalars(
        text("""SELECT DISTINCT a.grantee
        FROM pg_class r CROSS JOIN LATERAL aclexplode(r.relacl) a
        WHERE r.oid=ANY(:ids)
        UNION SELECT DISTINCT p.grantee FROM pg_attribute col
        CROSS JOIN LATERAL aclexplode(col.attacl) p WHERE col.attrelid=ANY(:tables)"""),
        {
            "ids": [r["oid"] for r in old["tables"] + old["sequences"]],
            "tables": [r["oid"] for r in old["tables"]],
        },
    )
    for oid in grantees:
        grantee = (
            "PUBLIC"
            if oid == 0
            else quote(c.scalar(text("SELECT pg_get_userbyid(:oid)"), {"oid": oid}))
        )
        c.execute(text(f"GRANT USAGE ON SCHEMA {quote(target)} TO {grantee}"))
    # Table SET SCHEMA moves its indexes, constraints, row/array types and owned sequences.
    for table in old["tables"]:
        c.execute(
            text(
                f"ALTER TABLE {quote(source)}.{quote(table['relname'])} SET SCHEMA {quote(target)}"
            )
        )
    after = associated(c, old["tables"], old["sequences"])
    namespace = c.scalar(text("SELECT to_regnamespace(:name)::oid"), {"name": target})
    expected = {
        **before,
        "relations": [
            dict(r, relnamespace=namespace) if r["oid"] in before["moving"] else r
            for r in before["relations"]
        ],
        "types": [r[:-1] + [namespace] for r in before["types"]],
        "constraints": [r[:-1] + [namespace] for r in before["constraints"]],
    }
    if after != expected or fingerprints(c, target, old["tables"]) != hashes:
        raise ValueError("Airflow move changed data, OIDs, physical storage, ACLs or dependencies")
    for seq in old["sequences"]:
        observed = list(
            c.execute(
                text(f"SELECT last_value,is_called FROM {quote(target)}.{quote(seq['relname'])}")
            ).one()
        )
        if observed != sequence_values[seq["oid"]]:
            raise ValueError("Airflow sequence state changed")
    if business != relations(c, source):
        raise ValueError("Airflow migration affected non-Airflow public objects")
    assert_reviewed(c, inventory(c, target))
    return dict(
        status="airflow_moved_exactly",
        tables=60,
        sequences=18,
        indexes=len(before["indexes"]),
        constraints=len(before["constraints"]),
        row_types=len(before["types"]),
        triggers=len(before["triggers"]),
        rows_verified=sum(r["rows"] for r in hashes.values()),
        airflow_version=LAYOUT["alembic_revision"],
        physical_storage_unchanged=True,
    )


def create_schema(c, name):
    owner = c.scalar(
        text("SELECT nspowner::regrole::text FROM pg_namespace WHERE nspname=:n"), {"n": name}
    )
    if owner is not None and owner not in {"postgres", "rol_airflow"}:
        raise ValueError("Unexpected owner of the Airflow target schema")
    c.execute(text(f"CREATE SCHEMA IF NOT EXISTS {quote(name)} AUTHORIZATION postgres"))
    c.execute(text(f"REVOKE ALL ON SCHEMA {quote(name)} FROM PUBLIC"))
    # Preserve access for the existing historical owner; never introduce a login/role.
    if c.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='rol_airflow')")):
        c.execute(text(f"GRANT USAGE,CREATE ON SCHEMA {quote(name)} TO rol_airflow"))
