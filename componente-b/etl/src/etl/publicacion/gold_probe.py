"""Same-database fixture probe: only pg_temp objects, always rolled back.

Does not invoke Alembic, change alembic_version, create gold, or load real datasets.
"""

from decimal import Decimal
from pathlib import Path

from psycopg import Error as PsycopgError
from sqlalchemy import insert, select, text, update
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError
from sqlalchemy.schema import CreateTable

from etl.bd.connection import require_local_postgres
from etl.publicacion.gold_load import copy_rows, reuse_existing
from etl.publicacion.gold_schema import artifact, metadata, release, tables


def probe_gold(engine):
    checks = []
    with engine.connect().execution_options(schema_translate_map={"public": "pg_temp"}) as c:
        transaction = c.begin()
        try:
            if c.scalar(text("SELECT current_database()")) != "observatorio_local":
                raise ValueError("Probe requires observatorio_local")
            require_local_postgres(c)
            before = c.scalar(text("SELECT version_num FROM public.etl_alembic_version"))
            gold_before = c.scalar(text("SELECT to_regnamespace('gold')::text"))
            publications_before = c.scalar(text("SELECT count(*) FROM public.publication_release"))
            c.execute(text("SET LOCAL lock_timeout='2s'"))
            c.execute(text("SET LOCAL statement_timeout='30s'"))
            for table in metadata.sorted_tables:
                ddl = str(
                    CreateTable(table).compile(
                        dialect=postgresql.dialect(),
                        schema_translate_map={"public": "pg_temp"},
                        compile_kwargs={"render_schema_translate": True},
                    )
                )
                # Render tokens explicitly; all objects are session-local TEMP tables.
                ddl = ddl.replace("__[SCHEMA_public]", "pg_temp")
                ddl = ddl.replace("CREATE TABLE pg_temp.", "CREATE TEMP TABLE ")
                c.exec_driver_sql(ddl)
            checks.append("temporary_structural_ddl")
            frozen = Path(__file__).resolve().parents[3] / "migrations/sql/0016_local_gold.sql"
            guards = frozen.read_text().split("CREATE FUNCTION gold.guard_release()", 1)[1]
            guards = "CREATE FUNCTION gold.guard_release()" + guards
            guards = guards.replace("gold.guard_release", "pg_temp.gold_guard_release")
            guards = guards.replace("gold.guard_dataset", "pg_temp.gold_guard_dataset")
            guards = guards.replace("gold.release", "pg_temp.gold_release")
            guards = guards.replace("gold.%I", "pg_temp.%I")
            guards = guards.replace("SCHEMA gold", "SCHEMA pg_temp")
            guards = guards.replace("tablename<>'release'", "tablename<>'gold_release'")
            guards = guards.replace(
                "schemaname='gold'",
                "schemaname=(SELECT nspname FROM pg_namespace WHERE oid=pg_my_temp_schema())",
            )
            c.execute(text(guards))
            checks.append("temporary_frozen_guards")
            key = c.scalar(
                insert(release)
                .values(
                    release_id="a" * 64,
                    manifest_sha256="b" * 64,
                    rule_version="fixture",
                    manifest={"fixture": True},
                    integration_state="loading",
                )
                .returning(release.c.release_key)
            )
            aid = c.scalar(
                insert(artifact)
                .values(
                    release_key=key,
                    artifact_path="fixture.parquet",
                    sha256="c" * 64,
                    row_count=7,
                    dataset="fixture",
                )
                .returning(artifact.c.artifact_id)
            )
            common = {
                "release_key": key,
                "artifact_id": aid,
                "artifact_row": 0,
                "expediente": 1,
                "anio": 2012,
            }
            oid, mid = "d" * 64, "e" * 64
            rows = {
                "empresa": {**common},
                "empresa_anio": {**common},
                "observacion_fuente": {**common, "observation_id": oid},
                "medida_observada": {
                    **common,
                    "measure_id": mid,
                    "observation_id": oid,
                    "concept": "activo",
                    "scope": "statement_total",
                    "unit": "USD_nominal",
                    "value": Decimal("123.123456"),
                    "value_exact": "123.123456",
                    "raw_value": "123,123456",
                    "quality_flags": [],
                },
                "medida_conciliada": {
                    **common,
                    "concept": "activo",
                    "scope": "statement_total",
                    "unit": "USD_nominal",
                    "value": Decimal("123.123456"),
                    "value_exact": "123.123456",
                    "status": "reported",
                    "selected_measure_id": mid,
                    "candidate_ids": [mid],
                    "quality_flags": [],
                    "ratio_eligible": True,
                },
                "indicador": {
                    **common,
                    "indicator": "fixture",
                    "status": "calculated",
                    "value": Decimal("0.123456789012"),
                    "value_exact": "0.1234567890123",
                    "operand_ids": [mid],
                },
            }
            for table in metadata.sorted_tables:
                if table.name.removeprefix("gold_") in rows:
                    copy_rows(
                        c, table, [[rows[table.name.removeprefix("gold_")]]], schema=("pg_temp")
                    )
            assert c.scalar(select(tables["medida_observada"].c.value)) == Decimal("123.123456")
            assert c.scalar(select(tables["indicador"].c.value_exact)) == "0.1234567890123"
            checks.append("native_copy_decimal_token_arrays")

            def rejected(table, row, state):
                try:
                    with c.begin_nested():
                        copy_rows(c, table, [[row]], schema="pg_temp")
                except (DBAPIError, PsycopgError) as error:
                    original = getattr(error, "orig", error)
                    assert original.sqlstate == state, str(original)
                    return
                raise AssertionError("Fixture unexpectedly accepted")

            rejected(tables["empresa"], rows["empresa"], "23505")
            rejected(tables["empresa_anio"], {**common, "expediente": 999}, "23503")
            rejected(
                tables["indicador"],
                {**rows["indicador"], "indicator": "bad", "reason": "blocked"},
                "23514",
            )
            rejected(
                tables["medida_observada"],
                {**rows["medida_observada"], "measure_id": "f" * 64, "value": Decimal("1e40")},
                "22003",
            )
            checks.extend(
                ["primary_key", "foreign_key", "indicator_constraint", "numeric_overflow"]
            )
            for name, value, reason in [("zero", Decimal(0), None), ("null", None, "missing")]:
                copy_rows(
                    c,
                    tables["indicador"],
                    [
                        [
                            {
                                **rows["indicador"],
                                "indicator": name,
                                "value": value,
                                "status": "calculated" if reason is None else "unavailable",
                                "reason": reason,
                            }
                        ]
                    ],
                    schema="pg_temp",
                )
            assert c.scalar(
                select(tables["indicador"].c.value).where(tables["indicador"].c.indicator == "zero")
            ) == Decimal(0)
            assert (
                c.scalar(
                    select(tables["indicador"].c.value).where(
                        tables["indicador"].c.indicator == "null"
                    )
                )
                is None
            )
            assert not c.scalar(
                text("SELECT has_table_privilege('rol_api', 'pg_temp.gold_indicador','SELECT')")
            )
            assert not c.scalar(
                text("SELECT has_table_privilege('rol_vistas', 'pg_temp.gold_indicador','INSERT')")
            )
            c.exec_driver_sql("GRANT SELECT ON pg_temp.gold_indicador TO rol_vistas")
            assert c.scalar(
                text("SELECT has_table_privilege('rol_vistas', 'pg_temp.gold_indicador','SELECT')")
            )
            checks.append("historical_nologin_role_acl")
            try:
                with c.begin_nested():
                    c.exec_driver_sql("SET LOCAL ROLE rol_vistas")
                    copy_rows(
                        c,
                        tables["indicador"],
                        [[{**rows["indicador"], "indicator": "forbidden_reader_write"}]],
                        schema="pg_temp",
                    )
            except (DBAPIError, PsycopgError) as error:
                assert getattr(error, "orig", error).sqlstate == "42501"
            else:
                raise AssertionError("Reader role could write fixtures")
            checks.append("historical_role_copy_denied")
            c.execute(
                update(release)
                .where(release.c.release_key == key)
                .values(integration_state="validated")
            )
            rejected(tables["indicador"], {**rows["indicador"], "indicator": "after"}, "P0001")
            plan = {
                "tables": {name: 3 if name == "indicador" else 1 for name in rows},
                "artifacts": 1,
                "manifest_sha256": "b" * 64,
            }
            assert reuse_existing(c, "a" * 64, plan)
            assert reuse_existing(c, "a" * 64, plan)
            checks.extend(["immutable_validated_release", "idempotent_reuse"])
        finally:
            transaction.rollback()
        assert c.scalar(text("SELECT to_regclass('pg_temp.gold_indicador')::text")) is None
        assert c.scalar(text("SELECT version_num FROM public.etl_alembic_version")) == before
        assert c.scalar(text("SELECT to_regnamespace('gold')::text")) == gold_before
        assert (
            c.scalar(text("SELECT count(*) FROM public.publication_release")) == publications_before
        )
        c.rollback()
    checks.append("rollback_and_unchanged_migration_head")
    return {
        "status": "fixture_probe_rolled_back",
        "database": "observatorio_local",
        "checks": checks,
        "migration_0016_executed": False,
        "real_gold_rows_loaded": 0,
    }
