"""Bounded read-only evidence for the academic connection transition."""

from sqlalchemy import text

from etl.bd.connection import require_local_postgres

LEGACY_LOGINS = ("rol_datos", "rol_api", "rol_api_privado", "rol_dbt", "rol_airflow")


def local_connection_status(engine):
    with engine.connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        c.execute(text("SET LOCAL statement_timeout='5s'"))
        require_local_postgres(c)

        def rows(sql):
            return [dict(row) for row in c.execute(text(sql)).mappings()]

        roles = rows("""SELECT rolname,rolcanlogin FROM pg_roles
            WHERE rolname IN ('postgres','rol_datos','rol_api','rol_api_privado',
                             'rol_dbt','rol_airflow','rol_asistente') ORDER BY rolname""")
        sessions = rows("""SELECT datname,usename,count(*) AS sessions FROM pg_stat_activity
            WHERE datname='observatorio_local' AND pid<>pg_backend_pid()
            GROUP BY datname,usename ORDER BY datname,usename""")
        revision = c.scalar(text("SELECT version_num FROM public.etl_alembic_version"))
        schema_tables = dict(
            c.execute(
                text("""SELECT n.nspname,count(c.oid)
            FROM pg_namespace n LEFT JOIN pg_class c ON c.relnamespace=n.oid AND c.relkind='r'
            WHERE n.nspname IN ('public','airflow') GROUP BY n.nspname""")
            ).all()
        )
        owners = rows("""SELECT pg_get_userbyid(refobjid) AS owner,
            classid::regclass::text AS catalog,count(*) AS dependencies FROM pg_shdepend
            WHERE deptype='o' AND refclassid='pg_authid'::regclass
            GROUP BY refobjid,classid ORDER BY owner,catalog""")
        releases = rows("""SELECT release_id,release_key,companies,observed_company_years,
            active,generation FROM public.v_gold_release WHERE active""")
        datasets = rows("""SELECT d.dataset,d.rows FROM public.v_gold_dataset d
            JOIN public.v_gold_release r USING(release_id,release_key)
            WHERE r.active ORDER BY d.dataset""")
    migrated = all(not r["rolcanlogin"] for r in roles if r["rolname"] in LEGACY_LOGINS)
    revision_number = (
        int(revision.split("_", 1)[0]) if revision and revision.split("_", 1)[0].isdigit() else 0
    )
    return {
        "status": "local_connections_validated"
        if (
            revision_number >= 18
            and migrated
            and not any(s["usename"] in LEGACY_LOGINS for s in sessions)
        )
        else "local_connection_transition_pending",
        "revision": revision,
        "schema_tables": schema_tables,
        "roles": roles,
        "sessions": sessions,
        "ownership_dependencies_preserved": owners,
        "active_gold": releases,
        "registered_datasets": datasets,
        "registered_rows": sum(d["rows"] for d in datasets),
        "note": "Registered metadata only; no full-table recount or dataset processing.",
    }
