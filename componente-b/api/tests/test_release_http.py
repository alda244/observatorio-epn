"""HTTP contract boundaries without external databases or story-specific subprocesses.

Publication SQL/permissions/rollback are covered by ETL's transactional release
suite; live Gold HTTP/SQL is covered by api.gold_smoke against the same business DB.
"""

import hashlib
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.releases import repository as repo
from api.releases.schemas import Filters
from api.releases.security import ReleaseError, encode_cursor


@pytest.fixture
def release_case(monkeypatch, tmp_path):
    token = "t" * 64
    monkeypatch.setenv("API_PRIVATE_TOKEN", token)
    monkeypatch.setenv("API_CURSOR_SECRET", "s" * 64)
    monkeypatch.setenv("API_RELEASE_STORAGE_ROOT", str(tmp_path))
    release = uuid4()
    body = b"synthetic fixture bytes\n"
    file = tmp_path / "exports/fixtures/data"
    file.parent.mkdir(parents=True)
    file.write_bytes(body)
    obj = {
        "area": "exports",
        "object_key": "fixtures/data",
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
    }
    monkeypatch.setattr(repo, "distribution", lambda *args: ({"release_id": release}, obj))
    with TestClient(app) as client:
        yield SimpleNamespace(
            client=client,
            release=release,
            body=body,
            file=file,
            headers={"Authorization": "Bearer " + token},
        )


@pytest.mark.parametrize("format", ["csv", "parquet", "dictionary", "methodology"])
def test_stream_verifies_checksum_length_and_pinned_release(release_case, format):
    case = release_case
    path = f"/v1/datasets/fixture/versiones/{case.release}/descargas/{format}"
    response = case.client.get(path, params={"poblacion": "synthetic"})
    assert response.status_code == 200
    assert response.content == case.body
    assert int(response.headers["content-length"]) == len(case.body)
    assert response.headers["x-checksum-sha256"] == hashlib.sha256(case.body).hexdigest()
    assert response.headers["x-release-id"] == str(case.release)
    assert str(case.file.parent) not in str(response.headers)


def test_corrupt_distribution_and_storage_failure_do_not_expose_paths(release_case, monkeypatch):
    from api.releases import router

    case = release_case
    path = f"/v1/datasets/fixture/versiones/{case.release}/descargas/csv"
    case.file.write_bytes(b"corrupt fixture")
    response = case.client.get(path)
    assert response.status_code == 503
    assert str(case.file) not in response.text

    def unavailable(obj):
        raise OSError("private-path-do-not-expose")

    monkeypatch.setattr(router, "verified_file", unavailable)
    response = case.client.get(path)
    assert response.status_code == 503
    assert "private-path-do-not-expose" not in response.text


def test_private_authentication_and_invalid_request_precede_storage(release_case):
    case = release_case
    path = f"/v1/privado/datasets/fixture/versiones/{case.release}/descargas/csv"
    assert case.client.get(path).status_code == 401
    assert case.client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert case.client.get(path, headers=[(b"Authorization", b"Bearer \xff")]).status_code == 401
    response = case.client.get(path, headers=case.headers)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert case.client.get(path + "?channel=public", headers=case.headers).status_code == 400


def test_missing_release_and_invalid_format_are_explicit(release_case, monkeypatch):
    def missing(*args):
        raise ReleaseError(404, "Versión no disponible")

    monkeypatch.setattr(repo, "distribution", missing)
    case = release_case
    path = f"/v1/datasets/fixture/versiones/{case.release}/descargas"
    assert case.client.get(path + "/csv").status_code == 404
    assert case.client.get(path + "/other").status_code == 400


def test_financial_contract_remains_exact_without_full_cohort_fixture(release_case, monkeypatch):
    case = release_case
    payload = {
        "expediente": 7,
        "anio": 2025,
        "grupo": "TEC",
        "en_piloto": False,
        "currency": "USD",
        "resource_id": str(uuid4()),
        "silver_sha256": "a" * 64,
        "silver_edition_id": str(uuid4()),
        "source_execution_id": str(uuid4()),
        "activo": "0.000000",
        "activo_status": "observed",
    }
    for key in ["liquidity", "working_capital", "leverage", "net_margin"]:
        payload[key] = None
        payload[key + "_reason"] = (
            "component_missing" if key == "working_capital" else "denominator_zero"
        )

    def page(access, dataset, filters, entity=None):
        assert access == "private"
        return {
            "release_id": case.release,
            "generation": 1,
            "dataset_id": dataset,
            "periodo": filters.periodo,
            "poblacion": filters.poblacion,
            "total": 1,
            "limit": filters.limit,
            "next_cursor": None,
            "datos": [dict(payload)],
        }, {"kind": "scvs_financial"}

    monkeypatch.setattr(repo, "page", page)
    response = case.client.get(
        "/v1/privado/datasets/scvs.financial.cohort/finanzas", headers=case.headers
    )
    assert response.status_code == 200
    row = response.json()["datos"][0]
    assert row["cuentas"]["activo"]["value"] == "0.000000"
    assert row["indicadores"]["liquidity"]["reason"] == "denominator_zero"


def test_old_cursor_resolves_its_version_after_active_generation_changes(monkeypatch):
    monkeypatch.setenv("API_CURSOR_SECRET", "s" * 64)
    original = uuid4()
    filters = Filters(periodo="2025", poblacion="synthetic", limit=1)
    scope = {
        "dataset": "fixture",
        "period": filters.periodo,
        "population": filters.poblacion,
        "group": None,
        "pilot": None,
        "limit": filters.limit,
        "channel": "public",
    }
    cursor = encode_cursor({"scope": scope, "release": str(original), "after": 1, "generation": 1})

    class Connection:
        def execute(self, query, bindings):
            assert "v_public_versions" in str(query)
            assert bindings["r"] == original
            return self

        def mappings(self):
            return self

        def one_or_none(self):
            return {"release_id": original, "generation": 1}

    selected, after, _, generation = repo.resolve(
        Connection(), "public", "fixture", filters.model_copy(update={"cursor": cursor})
    )
    assert selected["release_id"] == original and after == 1 and generation == 1
    with pytest.raises(ReleaseError):
        repo.resolve(
            Connection(), "public", "fixture", filters.model_copy(update={"cursor": cursor + "x"})
        )
