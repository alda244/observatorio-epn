"""Same-database fixtures: real SQL inside an outer transaction, never persistent releases.

Application transaction scopes become savepoints. The shared connection is locked:
threaded CAS tests exercise generation rejection, not independent-session concurrency.
"""

from contextlib import contextmanager
from threading import RLock

from sqlalchemy import create_engine, event, text


@contextmanager
def isolated_engine(url):
    real = create_engine(url, connect_args={"connect_timeout": 3})
    with real.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        outer = connection.begin()
        lock = RLock()
        if connection.scalar(text("SELECT current_database()")) != "observatorio_local":
            raise ValueError("Fixtures require observatorio_local")
        before = connection.execute(
            text("SELECT id FROM public.publication_release ORDER BY id")
        ).all()
        pointers = connection.execute(
            text(
                "SELECT * FROM public.publication_active ORDER BY product_i"
                "d,period,population,channel"
            )
        ).all()

        def prevent_commit(c):
            raise RuntimeError("Fixture outer transaction must never commit")

        event.listen(connection, "commit", prevent_commit)

        class ReadConnection:
            def __enter__(self):
                lock.acquire()
                self.transaction = connection.begin_nested()
                return self

            def __exit__(self, *args):
                try:
                    self.transaction.rollback()
                finally:
                    lock.release()

            def __getattr__(self, name):
                return getattr(connection, name)

            def execution_options(self, **options):
                if options.get("isolation_level", "REPEATABLE READ") != "REPEATABLE READ":
                    raise ValueError("Fixture transaction isolation is fixed")
                return self

            def begin(self):
                return connection.begin_nested()

        class FixtureEngine:
            url = real.url
            dialect = real.dialect

            def connect(self):
                return ReadConnection()

            @contextmanager
            def begin(self):
                with lock, connection.begin_nested():
                    role = connection.scalar(text("SELECT current_user"))
                    yield connection
                    # SET LOCAL ROLE normally resets at commit; our commit is a savepoint.
                    quote = connection.dialect.identifier_preparer.quote
                    connection.exec_driver_sql("SET LOCAL ROLE " + quote(role))

            def dispose(self):
                pass  # The fixture owns the physical connection lifetime.

        try:
            yield FixtureEngine()
        finally:
            outer.rollback()
            assert (
                connection.execute(
                    text("SELECT id FROM public.publication_release ORDER BY id")
                ).all()
                == before
            )
            assert (
                connection.execute(
                    text(
                        "SELECT * FROM public.publication_active ORDER BY "
                        "product_id,period,population,channel"
                    )
                ).all()
                == pointers
            )
    real.dispose()
