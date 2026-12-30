"""Targeted COPY disk guard and read-only PostgreSQL progress snapshots."""

import shutil
import threading
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text

from etl.common import log

MINIMUM_FREE_BYTES = 3 * 1024**3


class LoadGuard:
    """Cancel only this connection; let the surrounding transaction roll back."""

    def __init__(self, path: Path, driver, interval: float = 1):
        self.path, self.driver, self.interval = path, driver, interval
        self.stopped = threading.Event()
        self.failed = threading.Event()
        self.minimum_observed = shutil.disk_usage(path).free
        self.thread = threading.Thread(target=self._watch, daemon=True, name="gold-disk-guard")

    def check(self):
        free = shutil.disk_usage(self.path).free
        self.minimum_observed = min(self.minimum_observed, free)
        if free < MINIMUM_FREE_BYTES or self.failed.is_set():
            self.failed.set()
            raise RuntimeError("Gold COPY interrupted: free space below 3 GiB; rollback required")
        return free

    def _watch(self):
        while not self.stopped.wait(self.interval):
            try:
                self.check()
            except Exception:
                self.failed.set()
                log.error("Gold disk guard: cancelando la conexión de carga; rollback")
                try:
                    self.driver.cancel()
                except Exception:
                    log.error("No se pudo enviar cancelación; el próximo lote fallará")
                return

    def __enter__(self):
        self.check()
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stopped.set()
        self.thread.join(timeout=5)


def database_snapshot(engine, capacity_path: Path):
    """No table scans or schema changes. WAL counters are cluster-wide, not attribution."""
    with engine.connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        if c.scalar(text("SELECT current_database()")) != "observatorio_local":
            raise ValueError("Expected observatorio_local")
        wal = dict(
            c.execute(text("SELECT wal_records,wal_fpi,wal_bytes,stats_reset FROM pg_stat_wal"))
            .mappings()
            .one()
        )
        activity = [
            dict(row)
            for row in c.execute(
                text("""
            SELECT pid,application_name,state,wait_event_type,wait_event,
                   extract(epoch FROM now()-xact_start) AS transaction_seconds,
                   pg_blocking_pids(pid) AS blockers
            FROM pg_stat_activity WHERE datname=current_database()
              AND pid<>pg_backend_pid() AND usename=current_user
        """)
            ).mappings()
        ]
        progress = [
            dict(row)
            for row in c.execute(
                text("""
            SELECT p.pid,p.relid::regclass::text AS relation,p.command,p.type,
                   p.bytes_processed,p.bytes_total,p.tuples_processed,p.tuples_excluded
            FROM pg_stat_progress_copy p JOIN pg_stat_activity a USING(pid)
            WHERE a.datname=current_database() AND a.usename=current_user
        """)
            ).mappings()
        ]
        head = c.scalar(text("SELECT version_num FROM public.etl_alembic_version"))
        relations = [
            dict(row)
            for row in c.execute(
                text("""
            SELECT c.relname,pg_relation_size(c.oid) AS heap_bytes,
                   pg_indexes_size(c.oid) AS index_bytes,
                   pg_total_relation_size(c.oid) AS total_bytes
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND starts_with(c.relname,'gold_')
              AND c.relkind='r' ORDER BY c.relname
        """)
            ).mappings()
        ]
    return {
        "time_utc": datetime.now(UTC).isoformat(),
        "migration": head,
        "capacity_path": str(capacity_path.resolve()),
        "free_bytes": shutil.disk_usage(capacity_path).free,
        "guard_minimum_free_bytes": MINIMUM_FREE_BYTES,
        "wal_cluster_counters": wal,
        "activity": activity,
        "copy_progress": progress,
        "gold_relations": relations,
    }
