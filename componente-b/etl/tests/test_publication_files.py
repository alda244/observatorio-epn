"""The serving retirement gate checks actual bytes and lossless SQL equivalence."""

import hashlib
from decimal import Decimal
from io import BytesIO

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from etl.bd.publication_files_v1 import verify_publication_files
from etl.storage import LocalStore


class Rows(list):
    def mappings(self):
        return self

    def all(self):
        return self


def test_retirement_requires_verified_file_and_exact_payload(tmp_path):
    store = LocalStore(tmp_path / "objects")
    output = BytesIO()
    pq.write_table(
        pa.table({"id": [1], "value": pa.array([Decimal("9007199254740993.12")])}), output
    )
    body = output.getvalue()
    info = store.put(
        "artifacts", "fixture/data", BytesIO(body), sha256=hashlib.sha256(body).hexdigest()
    )
    obj = dict(id="fixture", area=info.area, key=info.key, size=info.size, sha256=info.sha256)
    payload = dict(id=1, value="9007199254740993.12")

    class Connection:
        def execute(self, query, parameters=None):
            sql = str(query)
            if "SELECT DISTINCT" in sql:
                return Rows([obj])
            if "SELECT i.*" in sql:
                return Rows(
                    [
                        dict(
                            obj,
                            release_id="fixture",
                            period="2025",
                            kind="synthetic",
                            record_count=1,
                        )
                    ]
                )
            return Rows(
                [dict(entity_id=1, fiscal_year=2025, category=None, in_pilot=None, payload=payload)]
            )

    assert verify_publication_files(Connection(), store) == dict(
        objects_verified=1, indexes_verified=1, sql_records_equivalent=True
    )
    with pytest.raises(ValueError, match="Real publications require"):
        verify_publication_files(Connection(), None)
    payload["value"] = "9007199254740993.13"
    with pytest.raises(ValueError, match="Parquet differs"):
        verify_publication_files(Connection(), store)
    # A read-only adapter must not create an absent storage root.
    with pytest.raises(FileNotFoundError):
        LocalStore(tmp_path / "missing", create=False)
    assert not (tmp_path / "missing").exists()
    (store.root / info.area / info.key).write_bytes(b"altered")
    with pytest.raises(ValueError, match="hash"):
        verify_publication_files(Connection(), store)
