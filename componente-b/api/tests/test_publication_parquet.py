"""Frozen publication pages preserve Decimal and cursor ordering without SQL copies."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from api.releases.security import ReleaseError
from api.releases.storage import parquet_page


@pytest.fixture
def publication(tmp_path, monkeypatch):
    monkeypatch.setenv("API_RELEASE_STORAGE_ROOT", str(tmp_path))
    path = tmp_path / "artifacts/releases/data"
    path.parent.mkdir(parents=True)
    pq.write_table(
        pa.table(
            {
                "id": [3, 1, 2],
                "value": pa.array(
                    [Decimal("9007199254740993.123456"), None, Decimal("0.000000")],
                    pa.decimal128(38, 6),
                ),
            }
        ),
        path,
    )
    obj = dict(
        area="artifacts",
        object_key="releases/data",
        bytes=path.stat().st_size,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    return obj, dict(kind="synthetic", period="2025", record_count=3), path


def test_page_order_null_exact_value_and_total(publication):
    obj, release, _ = publication
    rows, total = parquet_page(obj, release, after=0, limit=1)
    assert total == 3 and [r["entity_id"] for r in rows] == [1, 2]
    assert rows[0]["payload"]["value"] is None
    assert rows[1]["payload"]["value"] == "0.000000"
    rows, total = parquet_page(obj, release, after=2, limit=1)
    assert total == 3 and rows[0]["payload"]["value"] == "9007199254740993.123456"


def test_page_checks_checksum_and_manifest_count(publication):
    obj, release, path = publication
    with pytest.raises(ReleaseError, match="Distribución no disponible"):
        parquet_page({**obj, "object_key": "missing"}, release, after=0, limit=1)
    with pytest.raises(ReleaseError):
        parquet_page(obj, {**release, "record_count": 99}, after=0, limit=1)
    path.write_bytes(b"corrupt")
    with pytest.raises(ReleaseError):
        parquet_page(obj, release, after=0, limit=1)


def test_page_filtered_entity_uses_same_total_semantics(publication):
    obj, release, _ = publication
    rows, total = parquet_page(obj, release, after=0, limit=10, entity=2)
    assert total == 1 and [r["entity_id"] for r in rows] == [2]


def test_concurrent_pages_keep_exact_values_and_stable_cursor(publication):
    obj, release, _ = publication
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: parquet_page(obj, release, after=2, limit=1), range(16)))
    assert all(result == results[0] for result in results)
    rows, total = results[0]
    assert total == 3 and rows[0]["payload"]["value"] == "9007199254740993.123456"
