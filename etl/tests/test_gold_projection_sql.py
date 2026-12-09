"""Opt-in storage cutover fixtures in pg_temp; no public DDL or real Gold writes."""

import os
from importlib.resources import files

import pytest
from sqlalchemy import create_engine, insert, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from etl.config import database_url
from etl.publicacion.gold_projection import _query_signature
from etl.publicacion.gold_schema import artifact, metadata, release, tables


def test_fresh_and_existing_gold_storage_cutover_rolls_back():
    if os.getenv("GOLD_PROJECTION_SQL_TESTS") != "1":
        pytest.skip("Opt-in pg_temp storage integration")
    engine = create_engine(database_url(), connect_args={"connect_timeout": 3})
    with engine.connect().execution_options(schema_translate_map={"public": "pg_temp"}) as c:
        transaction = c.begin()
        before = c.scalar(text("SELECT version_num FROM public.etl_alembic_version"))
        try:
            for table in metadata.sorted_tables:
                ddl = str(
                    CreateTable(table).compile(
                        dialect=postgresql.dialect(),
                        schema_translate_map={"public": "pg_temp"},
                        compile_kwargs={"render_schema_translate": True},
                    )
                ).replace("__[SCHEMA_public]", "pg_temp")
                c.exec_driver_sql(ddl.replace("CREATE TABLE pg_temp.", "CREATE TEMP TABLE "))
            sql = files("etl.contracts").joinpath("definitions/gold_projections_v3.sql").read_text()
            c.exec_driver_sql(sql.replace("public.", "pg_temp."))
            assert c.scalar(text("SELECT count(*) FROM pg_temp.gold_coverage_projection")) == 0
            c.execute(
                insert(release).values(
                    release_key=1,
                    release_id="fixture",
                    manifest_sha256="fixture",
                    manifest={},
                    rule_version="master-v3-approved/local-gold-v1",
                    integration_state="loading",
                )
            )
            for aid, dataset in enumerate(
                ["empresa", "cobertura_empresa_anio", "panel_comun_observado"], 1
            ):
                c.execute(
                    insert(artifact).values(
                        artifact_id=aid,
                        release_key=1,
                        artifact_path=dataset + ".parquet",
                        sha256="fixture",
                        row_count=0,
                        dataset=dataset,
                    )
                )
            c.execute(
                insert(tables["empresa"]),
                [
                    dict(
                        release_key=1,
                        artifact_id=1,
                        artifact_row=i,
                        expediente=e,
                        categoria_referencia=cat,
                    )
                    for i, (e, cat) in enumerate([(1, "TEC"), (4, "G")])
                ],
            )
            annual = [(1, 2012), (1, 2013), (4, 2013)]
            c.execute(
                insert(tables["empresa_anio"]),
                [
                    dict(release_key=1, artifact_id=1, artifact_row=i, expediente=e, anio=y)
                    for i, (e, y) in enumerate(annual)
                ],
            )
            c.execute(
                insert(tables["cobertura_empresa_anio"]),
                [
                    dict(
                        release_key=1,
                        artifact_id=2,
                        artifact_row=i * 14 + y - 2012,
                        expediente=e,
                        anio=y,
                        categoria_referencia=cat,
                        observed=(e, y) in annual,
                    )
                    for i, (e, cat) in enumerate([(1, "TEC"), (4, "G")])
                    for y in range(2012, 2026)
                ],
            )
            c.execute(
                insert(tables["panel_comun_observado"]),
                [dict(release_key=1, artifact_id=3, artifact_row=0, expediente=1)],
            )
            for name, candidate in [
                ("cobertura_empresa_anio", "gold_coverage_projection"),
                ("panel_comun_observado", "gold_common_panel_projection"),
            ]:
                original = "gold_" + name
                assert _query_signature(c, f"SELECT * FROM pg_temp.{original}") == _query_signature(
                    c, f"SELECT * FROM pg_temp.{candidate}"
                )
                assert not c.scalar(
                    text(f"""SELECT EXISTS(
                    (SELECT * FROM pg_temp.{original} EXCEPT ALL SELECT * FROM pg_temp.{candidate})
                    UNION ALL
                    (SELECT * FROM pg_temp.{candidate} EXCEPT ALL SELECT * FROM pg_temp.{original}))
                    """)
                )
                c.exec_driver_sql(f"DROP TABLE pg_temp.{original} RESTRICT")
                c.exec_driver_sql(f"ALTER VIEW pg_temp.{candidate} RENAME TO {original}")
            assert (
                c.scalar(
                    text("""SELECT count(*) FROM pg_class WHERE
                relnamespace=pg_my_temp_schema() AND relkind='r' AND relname LIKE 'gold_%'""")
                )
                == 19
            )
            assert c.scalar(text("SELECT count(*) FROM pg_temp.gold_cobertura_empresa_anio")) == 28
        finally:
            transaction.rollback()
        assert c.scalar(text("SELECT version_num FROM public.etl_alembic_version")) == before
        assert c.scalar(text("SELECT to_regclass('pg_temp.gold_release')")) is None
    engine.dispose()
