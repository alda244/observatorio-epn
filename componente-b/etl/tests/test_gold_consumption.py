"""Orchestration verifies existing consumption and refuses inconsistent surfaces."""

import pytest

from etl.publicacion import consumption as gold


@pytest.fixture
def surfaces(monkeypatch):
    state = {
        "status": "local_connections_validated",
        "active_gold": [{"release_id": "a" * 64, "generation": 7, "companies": 3}],
        "registered_datasets": [{"dataset": "empresa", "rows": 3}],
        "schema_tables": {"public": 30, "airflow": 60},
    }
    monkeypatch.setattr(gold, "local_connection_status", lambda _: state)
    replies = {
        "/v1/privado/gold/releases/activo": (200, {"release_id": "a" * 64}),
        "/v1/privado/gold/datasets": (200, {"datos": [{"dataset": "empresa"}]}),
        "/v1/empresas?limit=1": (200, {"total": 3}),
    }

    def request(req):
        path = req.full_url.removeprefix("http://api")
        if path.startswith("/v1/privado") and not req.has_header("Authorization"):
            return 401, None
        return replies[path]

    return state, replies, request


def test_verifies_dynamic_release_membership_and_authentication(surfaces):
    _, _, request = surfaces
    result = gold.verify_consumption(None, "http://api", "token", request=request)
    assert result["status"] == "gold_consumption_verified"
    assert result["generation"] == 7
    assert result["directory_total"] == 3


@pytest.mark.parametrize("surface", ["release", "directory", "catalog", "authentication"])
def test_inconsistent_consumption_fails_closed(surfaces, surface):
    _, replies, request = surfaces
    if surface == "release":
        replies["/v1/privado/gold/releases/activo"] = (200, {"release_id": "b" * 64})
    elif surface == "directory":
        replies["/v1/empresas?limit=1"] = (200, {"total": 2})
    elif surface == "catalog":
        replies["/v1/privado/gold/datasets"] = (200, {"datos": []})
    else:
        previous = request

        def request(req):
            if not req.has_header("Authorization") and "/privado/" in req.full_url:
                return 200, {}
            return previous(req)

    with pytest.raises(ValueError):
        gold.verify_consumption(None, "http://api", "token", request=request)


@pytest.mark.parametrize(
    ("revision", "tables"), [("0028_company_profiles", 31), ("0029_bce_pib", 32)]
)
def test_consumption_checks_each_additive_revision(surfaces, revision, tables):
    state, _, request = surfaces
    state["revision"] = revision
    state["schema_tables"]["public"] = tables
    gold.verify_consumption(None, "http://api", "token", request=request)
    state["schema_tables"]["airflow"] -= 1
    with pytest.raises(ValueError, match="60 Airflow"):
        gold.verify_consumption(None, "http://api", "token", request=request)
