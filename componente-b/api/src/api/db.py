import re
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache

from sqlalchemy import Connection, Engine, create_engine, text

from api.config import database_url, setting


@cache
def engine() -> Engine:
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3, "options": "-c default_transaction_read_only=on"},
    )


@cache
def db_role() -> str | None:
    """Rol sin login que asumen las lecturas (`API_DB_ROLE`), para probar o aplicar mínimo
    privilegio sin cambiar la credencial de conexión. Sin valor, se usa el rol de la conexión."""
    role = setting("API_DB_ROLE")
    if role and not re.fullmatch(r"rol_[a-z_]{2,40}", role):
        raise ValueError("API_DB_ROLE debe ser un rol rol_* válido")
    return role or None


@contextmanager
def read_only_connection(*, timeout: str | None = "5s") -> Iterator[Connection]:
    """Repeatable-read connection; the engine already enforces read-only at the session level."""
    with engine().connect().execution_options(isolation_level="REPEATABLE READ") as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        if role := db_role():
            c.execute(text(f"SET LOCAL ROLE {role}"))
        if timeout:
            c.execute(text(f"SET LOCAL statement_timeout='{timeout}'"))
        yield c
