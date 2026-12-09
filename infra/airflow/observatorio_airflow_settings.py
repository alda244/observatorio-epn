"""Driver-specific Airflow connection arguments; never change postgres role defaults.

Airflow imports these mappings through sql_alchemy_connect_args[_async]. ETL's
separate interpreter does not read Airflow settings and continues to use public.
"""

METADATA_SCHEMA = "airflow"
SEARCH_PATH = "airflow,public"
SYNC_CONNECT_ARGS = {
    "options": f"-c search_path={SEARCH_PATH} -c application_name=observatorio_airflow"
}
ASYNC_CONNECT_ARGS = {
    "server_settings": {"search_path": SEARCH_PATH, "application_name": "observatorio_airflow"}
}


def verify():
    """Read-only post-restart check of both actual Airflow engines; no secrets printed."""
    import asyncio
    import json

    from airflow import settings
    from sqlalchemy import text

    sql = text("""SELECT current_database() AS database,current_user AS username,
        current_schema() AS schema,current_setting('search_path') AS search_path,
        to_regclass('alembic_version')::oid AS resolved_version,
        to_regclass('airflow.alembic_version')::oid AS airflow_version""")

    def checked(row):
        if (
            (row["database"], row["username"], row["schema"])
            != ("observatorio_local", "postgres", METADATA_SCHEMA)
            or row["resolved_version"] is None
            or row["resolved_version"] != row["airflow_version"]
        ):
            raise ValueError("Airflow engine resolved an unexpected database/user/version schema")
        return dict(row)

    with settings.engine.connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        sync = checked(c.execute(sql).mappings().one())

    async def asynchronous():
        async with settings.async_engine.connect() as c:
            await c.execute(text("SET TRANSACTION READ ONLY"))
            return checked((await c.execute(sql)).mappings().one())

    print(
        json.dumps(
            {
                "status": "airflow_connections_verified",
                "sync": sync,
                "async": asyncio.run(asynchronous()),
            }
        )
    )


if __name__ == "__main__":
    verify()
