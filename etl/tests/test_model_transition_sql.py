"""Actual Alembic 0021->0026 in pg_temp, empty and bounded legacy fixtures.

All DDL/data/version writes are redirected to this session's temporary schema.
Never copies Gold facts, financial history or any Airflow relation.
"""

import json
import os
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError
from sqlalchemy.schema import CreateTable

from etl.bd.model_transition_v1 import (
    CONTROL,
    PRESERVED,
    PUBLICATION,
    UNUSED,
    digest,
    table_evidence,
)
from etl.publicacion.gold_schema import STORAGE_CONTRACT
from etl.publicacion.gold_schema import metadata as gold_metadata


class TemporaryConnection:
    def __init__(self, connection, schema):
        self.connection, self.schema = connection, schema
        self.relations = set(
            connection.scalars(
                text("SELECT relname FROM pg_class WHERE relnamespace=pg_my_temp_schema()")
            )
        )

    def execute(self, statement, parameters=None):
        sql = (
            str(statement)
            .replace("public.", self.schema + ".")
            .replace("'public'", "'" + self.schema + "'")
        )
        params = {
            k: v.replace("public.", self.schema + ".")
            if isinstance(v, str) and v.startswith("public.")
            else v
            for k, v in (parameters or {}).items()
        }
        return self.connection.execute(text(sql), params)

    def scalar(self, statement, parameters=None):
        result = self.execute(statement, parameters).scalar()
        if isinstance(result, str) and any(
            n in str(statement) for n in ("pg_get_viewdef", "pg_get_triggerdef")
        ):
            result = result.replace(self.schema + ".", "public.").replace("pg_temp.", "public.")
            if "pg_get_viewdef" in str(statement):
                for name in self.relations:
                    result = re.sub(
                        r"\b(FROM|JOIN)\s+(" + re.escape(name) + r")\b", r"\1 public.\2", result
                    )
            return result
        return result

    def scalars(self, statement, parameters=None):
        return self.execute(statement, parameters).scalars()


def seed_populated_transition_fixture(temporary):
    """Seed bounded, deterministic legacy/Gold history in this session's pg_temp schema."""
    temporary.execute(
        text(
            "INSERT INTO public.empresa(expediente,nombre,ciiu,grupo) "
            "VALUES(1,'Legacy','J6201.01','TEC')"
        )
    )
    temporary.execute(
        text("""INSERT INTO public.cifras_anuales
        (expediente,anio,empleados,tiene_alerta,en_universo_ese_anio)
        VALUES(1,2025,0,false,true)""")
    )
    release_key = temporary.scalar(
        text("""INSERT INTO public.gold_release
        (release_id,manifest_sha256,rule_version,manifest,integration_state)
        VALUES(:release_id,:sha,'master-v3-approved/local-gold-v1',
               '{"source":"deterministic-test-fixture"}'::jsonb,'validated')
        RETURNING release_key"""),
        {"release_id": "e" * 64, "sha": "a" * 64},
    )
    artifact_id = temporary.scalar(
        text("""INSERT INTO public.gold_artifact
        (release_key,artifact_path,sha256,row_count,dataset)
        VALUES(:release_key,'enterprise.csv',:sha,1,'empresa')
        RETURNING artifact_id"""),
        {"release_key": release_key, "sha": "b" * 64},
    )
    temporary.execute(
        text("""INSERT INTO public.gold_empresa
        (release_key,artifact_id,artifact_row,expediente,anio,ciiu,ventas,
         categoria_referencia,motivo_seleccion,seleccionada,nombre,ruc_referencia)
        VALUES(:release_key,:artifact_id,0,2,2025,'J6201.01',100.000000,
               'TEC','fixture',true,'Gold fixture','1790012345001')"""),
        {"release_key": release_key, "artifact_id": artifact_id},
    )
    temporary.execute(
        text("""INSERT INTO public.publication_gold_activation
        (channel,generation,release_id,actor,reason)
        VALUES('private',1,:release_id,'ci','Deterministic migration fixture')"""),
        {"release_id": "e" * 64},
    )

    # The archived fixture exercises the exact closed authored-fixtures-v1 contract.
    source_sha = "c" * 64
    contract = {
        "sha256": source_sha,
        "institution": "Observatorio EPN - fixtures sinteticos propios",
        "resource_url": "https://example.invalid/releases-fixtures",
        "fields": {"id": "integer", "value": "integer"},
        "primary_key": ["id"],
        "nullable_fields": [],
        "unit": "synthetic integer",
        "publication_restrictions": ["synthetic_only"],
    }
    manifest = {
        "accounts": 0,
        "indicators": 0,
        "input": {"sha256": source_sha, "contract": contract},
    }
    build_id = "10000000-0000-4000-8000-000000000001"
    fixture_release_id = "20000000-0000-4000-8000-000000000001"
    temporary.execute(
        text("""INSERT INTO public.publication_product(id,definition)
        VALUES('synthetic.ci-fixture','{"kind":"synthetic"}'::jsonb)""")
    )
    temporary.execute(
        text("""INSERT INTO public.publication_build(id,kind,seal)
        VALUES(:id,'synthetic',CAST(:seal AS jsonb))"""),
        {
            "id": build_id,
            "seal": json.dumps({"authored_fixture": True, "input_sha256": source_sha}),
        },
    )
    temporary.execute(
        text("""INSERT INTO public.publication_release
        (id,product_id,period,population,build_id,identity_sha256,manifest)
        VALUES(:id,'synthetic.ci-fixture','2025','synthetic',:build_id,:identity,
        CAST(:manifest AS jsonb))"""),
        {
            "id": fixture_release_id,
            "build_id": build_id,
            "identity": "d" * 64,
            "manifest": json.dumps(manifest),
        },
    )


@pytest.mark.parametrize("populated", [False, True])
def test_all_new_migrations_preserve_evidence_and_target_count(tmp_path, populated):
    if os.getenv("MODEL_TRANSITION_SQL_TESTS") != "1":
        pytest.skip("Opt-in full migration fixtures in pg_temp")
    test_database_url = os.getenv("TEST_DATABASE_URL")
    if not test_database_url:
        raise RuntimeError("MODEL_TRANSITION_SQL_TESTS requires an isolated TEST_DATABASE_URL")
    engine = create_engine(test_database_url, connect_args={"connect_timeout": 3})
    with engine.connect() as c:
        outer = c.begin()
        try:
            c.execute(text("SET LOCAL timezone='UTC'"))
            # Catalog reflection is structural only. Airflow and Gold row data are excluded.
            names = (
                list(UNUSED + PUBLICATION + CONTROL + PRESERVED)
                + [
                    "empresa",
                    "cifras_anuales",
                    "ficha",
                    "documento",
                    "indicador_sector",
                    "seccion_ciiu",
                    "etl_alembic_version",
                ]
                + [
                    t.name
                    for t in gold_metadata.tables.values()
                    if t.name.removeprefix("gold_") not in STORAGE_CONTRACT["derived_relations"]
                ]
            )
            model = MetaData(schema="public")
            model.reflect(c, only=names)
            for table in model.sorted_tables:
                for col in table.c:
                    if (
                        col.identity is None
                        and col.server_default
                        and "nextval" in str(col.server_default.arg)
                    ):
                        col.server_default = None
                ddl = str(
                    CreateTable(table).compile(
                        dialect=postgresql.dialect(),
                        schema_translate_map={"public": "pg_temp"},
                        compile_kwargs={"render_schema_translate": True},
                    )
                )
                ddl = ddl.replace("__[SCHEMA_public]", "pg_temp").replace(
                    "CREATE TABLE pg_temp.", "CREATE TEMP TABLE "
                )
                c.exec_driver_sql(ddl)
            schema = c.scalar(
                text("SELECT nspname FROM pg_namespace WHERE oid=pg_my_temp_schema()")
            )
            temporary = TemporaryConnection(c, schema)
            assert "serving_release_index" in temporary.relations
            c.execute(text("SET LOCAL search_path=pg_catalog"))
            definition = c.scalar(
                text("SELECT pg_get_functiondef('public.control_immutable_row()'::regprocedure)")
            )
            temporary.execute(text(definition))
            for relation in PRESERVED:
                temporary.execute(
                    text(
                        f"CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON "
                        f"public.{relation} FOR EACH ROW EXECUTE FUNCTION "
                        f"public.control_immutable_row()"
                    )
                )
            # Clone view definitions in dependency order, including Gold's two views.
            views = {
                r.oid: (r.relname, r.definition)
                for r in c.execute(
                    text("""SELECT oid,relname,pg_get_viewdef(oid,true) definition
                FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='v'""")
                )
                if populated or not r.relname.startswith("v_gold_")
            }
            dependencies = {oid: set() for oid in views}
            for owner, parent in c.execute(
                text("""SELECT r.ev_class,d.refobjid FROM pg_rewrite r
                JOIN pg_depend d ON d.objid=r.oid WHERE r.ev_class<>d.refobjid""")
            ):
                if owner in views and parent in views:
                    dependencies[owner].add(parent)
            while views:
                ready = [oid for oid in views if not (dependencies[oid] & views.keys())]
                assert ready, "Cyclic view dependencies"
                for oid in ready:
                    name, definition = views.pop(oid)
                    temporary.execute(text(f"CREATE VIEW public.{name} AS " + definition))
            if populated:
                seed_populated_transition_fixture(temporary)
            temporary.execute(
                text("INSERT INTO public.etl_alembic_version VALUES('0021_gold_storage')")
            )
            visible_names = (
                "serving_v_public_versions",
                "serving_v_private_versions",
                "serving_v_public_active",
                "serving_v_private_active",
                "serving_v_public_distributions",
                "serving_v_private_distributions",
                "v_gold_release",
            )
            visible_before = {
                n: sorted(temporary.scalars(text(f"SELECT row_to_json(t)::text FROM public.{n} t")))
                for n in visible_names
                if temporary.scalar(text("SELECT to_regclass(:n)"), {"n": "public." + n})
            }
            tables = {
                n: table_evidence(temporary, n) for n in UNUSED + PUBLICATION + CONTROL + PRESERVED
            }
            archive = {"version": 1, "database": "observatorio_local", "tables": tables}
            fingerprint = digest(archive)
            archive["sha256"] = fingerprint
            evidence = tmp_path / "evidence.json"
            evidence.write_text(json.dumps(archive))
            args = dict(
                approve_model_retirement="true",
                archive_historical_fixtures="true",
                retirement_evidence=str(evidence),
                retirement_digest=fingerprint,
            )
            scripts = ScriptDirectory.from_config(
                Config(str(Path(__file__).parents[1] / "alembic.ini"))
            )

            def upgrade_to(target):
                migration = MigrationContext.configure(
                    c,
                    opts={
                        "version_table": "etl_alembic_version",
                        "version_table_schema": schema,
                        "fn": lambda heads, ctx: scripts._upgrade_revs(target, heads),
                    },
                )
                with (
                    Operations.context(migration),
                    patch("alembic.op.get_bind", return_value=temporary),
                    patch("alembic.context.is_offline_mode", return_value=False),
                    patch("alembic.context.get_x_argument", return_value=args),
                ):
                    migration.run_migrations()

            upgrade_to("0023_publication_prepare")
            assert c.scalar(
                text("SELECT to_regclass(:relation)"),
                {"relation": f"{schema}.serving_release_index"},
            )
            publication_cutover = scripts.get_revision("0024_publication_cutover").module
            verify_files = publication_cutover.verify_publication_files

            def verify_with_serving_index(connection, *args, **kwargs):
                assert connection.scalar(
                    text("SELECT to_regclass(:relation)"),
                    {"relation": f"{schema}.serving_release_index"},
                )
                return verify_files(connection, *args, **kwargs)

            with patch.object(
                publication_cutover,
                "verify_publication_files",
                side_effect=verify_with_serving_index,
            ):
                upgrade_to("0026_business_identity")
            assert (
                c.scalar(text(f"SELECT version_num FROM {schema}.etl_alembic_version"))
                == "0026_business_identity"
            )
            count = c.scalar(
                text(
                    "SELECT count(*) FROM pg_class WHERE "
                    "relnamespace=pg_my_temp_schema() AND relkind='r'"
                )
            )
            assert count == 30
            assert c.scalar(
                text(
                    f"SELECT count(*) FROM {schema}.publication_release WHERE product_id "
                    f"LIKE 'synthetic.%'"
                )
            ) == len(
                [
                    r
                    for r in tables["publication_release"]["rows"]
                    if json.loads(r)["product_id"].startswith("synthetic.")
                ]
            )
            for name, before_rows in visible_before.items():
                archived_ids = {
                    json.loads(raw)["id"] for raw in tables["publication_release"]["rows"]
                }
                expected = [
                    raw for raw in before_rows if json.loads(raw)["release_id"] not in archived_ids
                ]
                assert (
                    sorted(
                        temporary.scalars(text(f"SELECT row_to_json(t)::text FROM public.{name} t"))
                    )
                    == expected
                )
            if populated:
                assert temporary.scalar(
                    text(
                        "SELECT identity_release_key IS NOT NULL FROM "
                        "public.empresa_referencia WHERE expediente=2"
                    )
                )
                assert (
                    temporary.scalar(
                        text("SELECT nombre FROM public.empresa_referencia WHERE expediente=1")
                    )
                    == "Legacy"
                )
                # Invalid writes must fail even when bypassing Python consumers.
                with pytest.raises(DBAPIError, match="Frozen ranking contract"):
                    with c.begin_nested():
                        temporary.execute(text("UPDATE public.cifras_anuales SET empleados=1"))
                with pytest.raises(DBAPIError, match="generation changed"):
                    with c.begin_nested():
                        temporary.execute(
                            text("""INSERT INTO public.publication_event
                            (product_id,period,population,channel,generation,action,
                             previous_id,release_id,actor,reason,payload)
                            SELECT product_id,period,population,channel,generation,'promote',
                                   release_id,release_id,'test','Stale event','{}'
                            FROM public.publication_active LIMIT 1""")
                        )
                with pytest.raises(DBAPIError, match="license/distributions"):
                    with c.begin_nested():
                        temporary.execute(
                            text("""INSERT INTO public.publication_event
                            (product_id,period,population,channel,generation,action,
                             previous_id,release_id,actor,reason,payload)
                            SELECT r.product_id,r.period,r.population,'public',1,'promote',
                                   NULL,r.id,'test','Unauthorized Gold publication','{}'
                            FROM public.publication_release r WHERE gold_release_key IS NOT NULL
                            LIMIT 1""")
                        )
                with pytest.raises(DBAPIError, match="Archived fixture cannot be activated"):
                    with c.begin_nested():
                        temporary.execute(
                            text("""INSERT INTO public.publication_event
                            (product_id,period,population,channel,generation,action,
                             previous_id,release_id,actor,reason,payload)
                            SELECT product_id,period,population,'private',1,'promote',
                                   NULL,id,'test','Archived fixture must fail','{}'
                            FROM public.publication_release WHERE archive_record IS NOT NULL
                            LIMIT 1""")
                        )
                with pytest.raises(DBAPIError, match="Archive status requires"):
                    with c.begin_nested():
                        temporary.execute(
                            text("""INSERT INTO public.publication_release
                            SELECT * FROM public.publication_release
                            WHERE archive_record IS NOT NULL LIMIT 1""")
                        )
                archived = (
                    temporary.execute(
                        text("""SELECT id,archive_record
                    FROM public.publication_release WHERE archive_record IS NOT NULL""")
                    )
                    .mappings()
                    .all()
                )
                assert len(archived) == len(tables["publication_release"]["rows"])
                from etl.bd.publication_archive_v1 import serving_evidence

                for row in archived:
                    assert row["archive_record"]["evidence_sha256"] == fingerprint
                    assert row["archive_record"]["serving_evidence"] == serving_evidence(
                        archive, row["id"]
                    )

            for relation in PRESERVED:
                cols = ",".join(col[0] for col in tables[relation]["columns"])
                current = set(
                    temporary.scalars(
                        text(
                            f"SELECT row_to_json(t)::text FROM (SELECT {cols} FROM "
                            f"public.{relation}) t"
                        )
                    )
                )
                assert set(tables[relation]["rows"]) <= current
        finally:
            outer.rollback()
        assert c.scalar(text("SELECT to_regclass('pg_temp.publication_release')")) is None
    engine.dispose()
