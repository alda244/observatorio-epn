"""Valida la propuesta de mínimo privilegio en una transacción revertida (opt-in).

Garantías que la prueba comprueba, no supone:

- Todas las lecturas del API ocurren en **una sola conexión** (mismo `pg_backend_pid`) donde se
  aplicó la propuesta; el pool del API no entrega ninguna conexión durante la prueba.
- El rol efectivo (`rol_api`) no es superusuario, no tiene BYPASSRLS, no es dueño de la tabla
  con RLS y la RLS está activa para él.
- Las cachés en memoria se vacían antes, de modo que se calculan con `rol_api`.
- Los recursos privados se deniegan: vistas sin permiso, filas SCVS ocultas por RLS, escritura
  imposible y rutas `/v1/privado` (incluida la descarga CSV) con 401 sin token.
- El rollback deshace todo: permisos, políticas, RLS y CONNECT son idénticos antes y después.

`LEAST_PRIVILEGE_REPORT=<ruta.json>` guarda los tiempos en frío y en caliente por endpoint."""

import json
import os
import time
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
    "/v1/contexto/tic/proyeccion",
    "/v1/calidad",
    "/v1/estado-datos",
]
PRIVATE_PATHS = [
    "/v1/privado/datasets/empresa/versiones/" + "a" * 64 + "/descargas/csv",
    "/v1/privado/empresas/384/registros/scvs",
    "/v1/privado/empresas/384/ficha",
    "/v1/privado/gold/datasets",
]
PRIVATE_VIEWS = ["v_gold_medida_observada", "v_gold_observacion_fuente", "v_bce_pib_anual"]
SNAPSHOT = """
    SELECT (SELECT relrowsecurity FROM pg_class
            WHERE oid = 'public.registro_empresa_fuente'::regclass),
           (SELECT count(*) FROM pg_policies WHERE schemaname = 'public'),
           (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND has_table_privilege('rol_api', c.oid, 'SELECT')),
           has_database_privilege('public', current_database(), 'CONNECT')
"""


def _statements(sql: str) -> list[str]:
    body = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    return [s.strip() for s in body.split(";") if s.strip()]


def _clear_caches():
    from api.repositories import analytics, companies, financial_variants, quality, tic

    for function in (
        analytics._sales_distribution,
        analytics._sector_evolution,
        companies._peer_distribution,
        companies._net_income_zero_share,
        financial_variants._load,
        quality._board,
        tic._load,
    ):
        if function is not None and hasattr(function, "cache_clear"):
            function.cache_clear()
    companies._FRESHNESS.clear()


def test_public_api_works_with_least_privilege_proposal(monkeypatch):
    if os.getenv("LEAST_PRIVILEGE_PROBE") != "1":
        pytest.skip("Opt-in: requiere observatorio_local; todo se revierte")
    import sys

    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, event, text

    import api.db as db
    from api.config import ROOT, database_url
    from api.main import app

    probe_engine = create_engine(database_url())
    with probe_engine.connect() as c:
        before = tuple(c.execute(text(SNAPSHOT)).one())
        c.rollback()

    # Otras pruebas arrancan la aplicación con su ciclo de vida, que precalienta cachés en un hilo
    # contra la base real; si sigue activo, sus conexiones contarían como fugas de la sonda.
    import threading

    for thread in threading.enumerate():
        if thread.name == "cache-warmup":
            thread.join(timeout=120)
    pool_checkouts = []

    def on_checkout(*args):
        pool_checkouts.append(1)

    event.listen(db.engine(), "checkout", on_checkout)
    _clear_caches()
    proposal = (ROOT / "infra/postgres/least_privilege_proposal.sql").read_text()
    pids, attributes, timings = set(), [], {}
    try:
        with probe_engine.connect() as connection:
            own_pid = connection.execute(text("SELECT pg_backend_pid()")).scalar()
            connection.rollback()
            outer = connection.begin()
            try:
                for statement in _statements(proposal):
                    connection.execute(text(statement))

                @contextmanager
                def as_public_role(*, timeout="5s"):
                    savepoint = connection.begin_nested()
                    try:
                        connection.execute(text("SET LOCAL ROLE rol_api"))
                        connection.execute(text("SET LOCAL statement_timeout='60s'"))
                        pids.add(connection.execute(text("SELECT pg_backend_pid()")).scalar())
                        if not attributes:
                            attributes.append(
                                connection.execute(
                                    text("""
                                    SELECT current_user, r.rolsuper, r.rolbypassrls,
                                           c.relowner::regrole::text = current_user,
                                           row_security_active('public.registro_empresa_fuente')
                                    FROM pg_roles r, pg_class c
                                    WHERE r.rolname = current_user
                                      AND c.oid = 'public.registro_empresa_fuente'::regclass""")
                                ).one()
                            )
                        yield connection
                    finally:
                        savepoint.rollback()

                original = db.read_only_connection
                for name, module in list(sys.modules.items()):
                    if name.startswith("api") and (
                        getattr(module, "read_only_connection", None) is original
                    ):
                        monkeypatch.setattr(module, "read_only_connection", as_public_role)
                client = TestClient(app, raise_server_exceptions=False)  # sin lifespan
                for phase in ("frio", "caliente"):
                    for path in PUBLIC_PATHS:
                        start = time.perf_counter()
                        status = client.get(path).status_code
                        elapsed = round((time.perf_counter() - start) * 1000)
                        timings.setdefault(path, {})[phase] = {"ms": elapsed, "codigo": status}
                failures = {p: t for p, t in timings.items() if t["frio"]["codigo"] != 200}
                assert failures == {}
                private = {p: client.get(p).status_code for p in PRIVATE_PATHS}
                assert set(private.values()) == {401}

                def run_as_public(sql):
                    savepoint = connection.begin_nested()
                    try:
                        connection.execute(text("SET LOCAL ROLE rol_api"))
                        return connection.execute(text(sql)).scalar()
                    finally:
                        savepoint.rollback()

                by_source = "SELECT count(*) FROM public.registro_empresa_fuente WHERE fuente='{}'"
                assert run_as_public(by_source.format("scvs")) == 0
                assert run_as_public(by_source.format("sri")) > 0
                for view in PRIVATE_VIEWS:
                    with pytest.raises(Exception, match="permission denied"):
                        run_as_public(f"SELECT 1 FROM public.{view} LIMIT 1")
                with pytest.raises(Exception, match="permission denied"):
                    run_as_public(
                        "INSERT INTO public.perfil_empresa "
                        "SELECT * FROM public.perfil_empresa LIMIT 0"
                    )
            finally:
                outer.rollback()
    finally:
        event.remove(db.engine(), "checkout", on_checkout)
        _clear_caches()

    assert pids == {own_pid}
    assert pool_checkouts == []
    user, superuser, bypass, owner, rls_active = attributes[0]
    assert (user, superuser, bypass, owner, rls_active) == ("rol_api", False, False, False, True)
    with probe_engine.connect() as c:
        after = tuple(c.execute(text(SNAPSHOT)).one())
    assert after == before
    report = os.getenv("LEAST_PRIVILEGE_REPORT")
    if report:
        with open(report, "w", encoding="utf-8") as stream:
            json.dump(
                {
                    "pid_unico": own_pid,
                    "conexiones_del_pool": len(pool_checkouts),
                    "rol_efectivo": {"usuario": user, "superusuario": superuser,
                                     "bypassrls": bypass, "dueno_tabla_rls": owner,
                                     "rls_activa": rls_active},
                    "privados_sin_token": private,
                    "estado_antes": list(before),
                    "estado_despues": list(after),
                    "tiempos_ms": timings,
                },
                stream, ensure_ascii=False, indent=2,
            )  # fmt: skip
