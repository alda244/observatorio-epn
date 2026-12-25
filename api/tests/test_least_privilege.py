"""Valida la propuesta de mínimo privilegio en una transacción revertida (opt-in).

Ejecuta los endpoints públicos en proceso sobre una única conexión: aplica
`infra/postgres/least_privilege_proposal.sql`, asume `rol_api` en un savepoint por lectura y
revierte todo al final. No cambia roles, permisos ni datos persistentes."""

import os
from contextlib import contextmanager

import pytest

PUBLIC_PATHS = [
    "/v1/empresas?limit=2",
    "/v1/empresas?grupo=TEC&provincia=PICHINCHA&limit=2",
    "/v1/empresas/384",
    "/v1/empresas/384/ficha-ampliada",
    "/v1/empresas/384/perfil-corporativo",
    "/v1/empresas/384/evolucion",
    "/v1/empresas/resumen-sectorial",
    "/v1/empresas/resumen-territorial",
    "/v1/empresas/ranking-publico?indicador=margen_neto",
    "/v1/empresas/sectores/C/evolucion",
    "/v1/contexto/tic",
    "/v1/calidad",
    "/v1/estado-datos",
]


def test_public_api_works_with_least_privilege_proposal(monkeypatch):
    if os.getenv("LEAST_PRIVILEGE_PROBE") != "1":
        pytest.skip("Opt-in: requiere observatorio_local; todo se revierte")
    import sys

    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, text

    import api.db as db
    from api.config import ROOT, database_url
    from api.main import app

    proposal = (ROOT / "infra/postgres/least_privilege_proposal.sql").read_text()
    statements = [
        s.strip()
        for s in "\n".join(
            line for line in proposal.splitlines() if not line.lstrip().startswith("--")
        ).split(";")
        if s.strip()
    ]
    engine = create_engine(database_url())
    with engine.connect() as connection:
        outer = connection.begin()
        try:
            for statement in statements:
                connection.execute(text(statement))

            @contextmanager
            def as_public_role(*, timeout="5s"):
                savepoint = connection.begin_nested()
                try:
                    connection.execute(text("SET LOCAL ROLE rol_api"))
                    connection.execute(text("SET LOCAL statement_timeout='60s'"))
                    yield connection
                finally:
                    savepoint.rollback()

            original = db.read_only_connection
            for name, module in list(sys.modules.items()):
                if name.startswith("api.") and (
                    getattr(module, "read_only_connection", None) is original
                ):
                    monkeypatch.setattr(module, "read_only_connection", as_public_role)
            client = TestClient(app, raise_server_exceptions=False)
            failures = {p: c for p in PUBLIC_PATHS if (c := client.get(p).status_code) != 200}
            assert failures == {}

            def count(role, sql):
                savepoint = connection.begin_nested()
                try:
                    connection.execute(text(f"SET LOCAL ROLE {role}"))
                    return connection.execute(text(sql)).scalar()
                finally:
                    savepoint.rollback()

            by_source = "SELECT count(*) FROM public.registro_empresa_fuente WHERE fuente='{}'"
            assert count("rol_api", by_source.format("scvs")) == 0
            assert count("rol_api", by_source.format("sri")) > 0
            assert count("rol_dbt", by_source.format("scvs")) > 0
            savepoint = connection.begin_nested()
            connection.execute(text("SET LOCAL ROLE rol_api"))
            with pytest.raises(Exception, match="permission denied"):
                connection.execute(
                    text(
                        "INSERT INTO public.perfil_empresa "
                        "SELECT * FROM public.perfil_empresa LIMIT 0"
                    )
                )
            savepoint.rollback()
        finally:
            outer.rollback()
