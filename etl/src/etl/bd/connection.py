"""Connection policy for the explicitly approved academic local database."""

from sqlalchemy import text


def require_local_postgres(connection):
    if (
        connection.scalar(text("SELECT current_database()")) != "observatorio_local"
        or connection.scalar(text("SELECT current_user")) != "postgres"
    ):
        raise ValueError("This operation requires postgres in observatorio_local (academic local)")
