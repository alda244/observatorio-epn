"""Keyset pages preserve release identity and reject tampered/cross-dataset cursors."""

from decimal import Decimal

import pytest

from api.releases.security import ReleaseError
from api.repositories import gold
from api.schemas.gold import GoldDatasetPage


class Connection:
    def __init__(self, rows):
        self.rows = rows
        self.query = None
        self.bindings = None

    def execute(self, query, bindings):
        self.query, self.bindings = str(query), bindings
        return self

    def mappings(self):
        return self.rows


@pytest.fixture
def catalog(monkeypatch):
    monkeypatch.setenv("API_CURSOR_SECRET", "s" * 64)
    monkeypatch.setattr(
        gold,
        "datasets",
        lambda *args: [
            {"dataset": "empresa", "rows": 3, "key_columns": ["expediente"], "release_key": 1}
        ],
    )


def test_keyset_cursor_is_pinned_and_decimal_is_exact(catalog):
    c = Connection([{"expediente": 1, "amount": Decimal("0.123456789012")}, {"expediente": 2}])
    first = gold.dataset_page(c, "a" * 64, "empresa", 1)
    assert '"0.123456789012"' in GoldDatasetPage.model_validate(first).model_dump_json()
    assert first["next_cursor"]
    gold.dataset_page(c, "a" * 64, "empresa", 1, first["next_cursor"])
    assert "(expediente) > (:key0)" in c.query
    assert c.bindings["key0"] == 1
    with pytest.raises(ReleaseError) as error:
        gold.dataset_page(c, "b" * 64, "empresa", 1, first["next_cursor"])
    assert error.value.status == 400


def test_unknown_dataset_never_interpolates_identifier(catalog):
    with pytest.raises(ReleaseError) as error:
        gold.dataset_page(Connection([]), "a" * 64, "empresa;drop table", 5)
    assert error.value.status == 404


def test_release_resolution_fails_closed_when_ambiguous():
    class Result(Connection):
        def all(self):
            return self.rows

        def mappings(self):
            return self

    with pytest.raises(ReleaseError) as error:
        gold.resolve_release(Result([{"release_id": "a"}, {"release_id": "b"}]))
    assert error.value.status == 503


def test_nonfinite_statistical_values_are_not_silently_converted_to_null():
    import json

    page = GoldDatasetPage(
        fingerprint="a" * 64,
        dataset="bce_serie",
        total=1,
        limit=1,
        next_cursor=None,
        datos=[{"valor": float("nan"), "missing": None}],
    )
    row = json.loads(page.model_dump_json())["datos"][0]
    assert row["valor"] == "NaN"
    assert row["missing"] is None
