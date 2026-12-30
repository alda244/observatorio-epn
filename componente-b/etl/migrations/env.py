"""Apply the Component B schema as its owner."""

from alembic import context
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from etl import config
from etl.bd.connection import require_local_postgres
from etl.bd.schema import DATABASE_SCHEMA, metadata

options = {
    "target_metadata": metadata,
    "version_table_schema": DATABASE_SCHEMA,
}

if context.is_offline_mode():
    context.configure(
        dialect_name="postgresql",
        literal_binds=True,
        version_table="etl_alembic_version",
        **options,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(config.database_url(), poolclass=NullPool)
    with engine.begin() as connection:
        require_local_postgres(connection)
        if connection.scalar(text("SELECT to_regclass('oro.alembic_version') IS NOT NULL")):
            connection.execute(text("ALTER TABLE oro.alembic_version SET SCHEMA public"))
        version_table = (
            "etl_alembic_version"
            if connection.scalar(
                text("SELECT to_regclass('public.etl_alembic_version') IS NOT NULL")
            )
            or not connection.scalar(
                text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
            )
            else "alembic_version"
        )
        context.configure(connection=connection, version_table=version_table, **options)
        with context.begin_transaction():
            context.run_migrations()
