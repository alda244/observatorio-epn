from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache

from sqlalchemy import Connection, Engine, create_engine, text

from api.config import database_url


@cache
def engine() -> Engine:
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3, "options": "-c default_transaction_read_only=on"},
    )


@contextmanager
def read_only_connection(*, timeout: str | None = "5s") -> Iterator[Connection]:
    """Repeatable-read connection; the engine already enforces read-only at the session level."""
    with engine().connect().execution_options(isolation_level="REPEATABLE READ") as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        if timeout:
            c.execute(text(f"SET LOCAL statement_timeout='{timeout}'"))
        yield c
