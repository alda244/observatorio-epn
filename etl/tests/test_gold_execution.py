"""Safe interruption and exact SQL verification, without real loads."""

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from etl.publicacion import gold_monitor
from etl.publicacion.gold_verify import compare_batch, equal_value


def test_disk_guard_cancels_only_its_driver(monkeypatch):
    driver = SimpleNamespace(cancel=lambda: cancellations.append(True))
    cancellations = []
    free = [10 * 1024**3]
    monkeypatch.setattr(gold_monitor.shutil, "disk_usage", lambda _: SimpleNamespace(free=free[0]))
    with gold_monitor.LoadGuard(Path("/"), driver, interval=0.01) as guard:
        free[0] = 2 * 1024**3
        assert guard.failed.wait(1)
        with pytest.raises(RuntimeError, match="rollback"):
            guard.check()
    assert cancellations == [True]


def test_low_space_prevents_guard_start(monkeypatch):
    monkeypatch.setattr(gold_monitor.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    with pytest.raises(RuntimeError, match="3 GiB"):
        with gold_monitor.LoadGuard(Path("/"), None):
            raise AssertionError("Guard admitted low disk space")


@pytest.mark.parametrize(
    "column,value",
    [
        ("value", Decimal("0.123456789013")),
        ("raw_value", "0"),
        ("quality_flags", []),
        ("operand_ids", ["other"]),
    ],
)
def test_exact_comparison_detects_numeric_and_lineage_loss(column, value):
    row = {
        "id": 1,
        "value": Decimal("0.123456789012"),
        "raw_value": "0.1234567890123",
        "quality_flags": ["balance_descuadrado"],
        "operand_ids": ["original"],
    }
    changed = {**row, column: value}
    with pytest.raises(ValueError, match="differs"):
        compare_batch([row], [changed], list(row), ["id"])
    compare_batch([row], [dict(row)], list(row), ["id"])


def test_empty_zero_null_nan_and_array_order_are_distinct():
    assert not equal_value(None, Decimal(0))
    assert not equal_value(None, [])
    assert not equal_value(["a", "b"], ["b", "a"])
    assert equal_value(float("nan"), float("nan"))
    with pytest.raises(ValueError, match="keys"):
        compare_batch([{"id": 1}], [{"id": 2}], ["id"], ["id"])


def test_postgres_disk_cancellation_rolls_back_temp_ddl(monkeypatch):
    import os
    import threading

    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import DBAPIError

    from etl.config import database_url

    if os.getenv("GOLD_POSTGRES_TESTS") != "1":
        pytest.skip("Opt-in same-database cancellation probe; no real Gold writes")
    engine = create_engine(database_url(), connect_args={"connect_timeout": 3})
    free = [10 * 1024**3]
    monkeypatch.setattr(gold_monitor.shutil, "disk_usage", lambda _: SimpleNamespace(free=free[0]))
    timer = threading.Timer(0.2, lambda: free.__setitem__(0, 2 * 1024**3))
    try:
        with engine.connect() as c:
            assert c.scalar(text("SELECT current_database()")) == "observatorio_local"
            c.rollback()
            with pytest.raises(DBAPIError) as caught:
                with c.begin():
                    c.execute(text("CREATE TEMP TABLE gold_guard_fixture (value numeric(38,6))"))
                    with gold_monitor.LoadGuard(
                        Path("/"), c.connection.driver_connection, interval=0.01
                    ):
                        timer.start()
                        c.execute(text("SELECT pg_sleep(5)"))
            assert caught.value.orig.sqlstate == "57014"
            assert c.scalar(text("SELECT to_regclass('pg_temp.gold_guard_fixture')::text")) is None
            c.rollback()
    finally:
        timer.cancel()
        engine.dispose()
