"""Valida que ETL, vistas SQL y Airflow funcionarían sin superusuario con la propuesta de
`infra/postgres/superuser_independence_proposal.sql`. Todo ocurre en una transacción que se
revierte: ni la propiedad de los objetos ni los roles quedan cambiados."""

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from etl.config import database_url

PROPOSAL = (
    Path(__file__).resolve().parents[2] / "infra/postgres/superuser_independence_proposal.sql"
)
ETL_ROLES = "rol_datos, rol_vistas, rol_control, rol_staging, rol_release"


def _statements(sql: str) -> list[str]:
    lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def test_proposal_statements_are_only_ownership_and_grants():
    for statement in _statements(PROPOSAL.read_text()):
        assert statement.split()[0] in ("SET", "ALTER", "GRANT"), statement
        assert "PASSWORD" not in statement and "CREATE ROLE" not in statement


def test_etl_sql_and_airflow_operations_without_superuser():
    if os.getenv("SUPERUSER_PROBE") != "1":
        pytest.skip("Opt-in: requiere observatorio_local; todo se revierte")
    engine = create_engine(database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as c:
            outer = c.begin()
            try:
                for statement in _statements(PROPOSAL.read_text()):
                    c.execute(text(statement))
                c.execute(text(f"CREATE ROLE probe_etl NOLOGIN IN ROLE {ETL_ROLES}"))
                c.execute(text("CREATE ROLE probe_airflow NOLOGIN IN ROLE rol_airflow"))
                c.execute(text("SET LOCAL ROLE probe_etl"))
                assert c.scalar(text("SELECT current_setting('is_superuser')")) == "off"
                foreign = (
                    c.execute(
                        text("""
                    SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relkind IN ('r', 'v', 'm', 'S', 'p')
                      AND NOT pg_has_role(current_user, c.relowner, 'USAGE')""")
                    )
                    .scalars()
                    .all()
                )
                assert foreign == []  # puede actuar como dueño de todo public
                c.execute(text("CREATE TABLE public.probe_superuser (id int)"))
                c.execute(text("CREATE VIEW public.probe_superuser_v AS SELECT id FROM "
                               "public.probe_superuser"))  # fmt: skip
                c.execute(text("ALTER TABLE public.probe_superuser ADD COLUMN valor numeric"))
                c.execute(text("UPDATE public.registro_empresa_fuente SET actualizado_en = "
                               "actualizado_en WHERE false"))  # fmt: skip
                c.execute(text("UPDATE public.perfil_empresa SET expediente = expediente "
                               "WHERE false"))  # fmt: skip
                c.execute(text("UPDATE public.etl_alembic_version SET version_num = version_num "
                               "WHERE false"))  # fmt: skip
                assert (
                    c.scalar(text("SELECT count(*) FROM public.v_gold_release WHERE active")) == 1
                )
                assert c.scalar(text("SELECT count(*) > 0 FROM public.v_ficha_empresa"))
                c.execute(text("RESET ROLE"))
                c.execute(text("SET LOCAL ROLE probe_airflow"))
                c.execute(text("CREATE TABLE airflow.probe_superuser (id int)"))
                assert c.scalar(text("SELECT count(*) FROM airflow.dag")) > 0
            finally:
                outer.rollback()
        with engine.connect() as c:
            assert c.scalar(text("SELECT to_regclass('public.probe_superuser')")) is None
            assert c.scalar(text("SELECT count(*) FROM pg_roles WHERE rolname LIKE 'probe_%'")) == 0
            owner = "SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid = "
            assert c.scalar(text(owner + "'public.perfil_empresa'::regclass")) == "postgres"
    finally:
        engine.dispose()
