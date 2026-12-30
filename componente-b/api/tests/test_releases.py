"""Contrato y seguridad de releases con fixtures locales, sin bases externas."""

import json
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.releases.schemas import financial


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_privado_requiere_credencial_antes_de_consultar_bd(client):
    r = client.get("/v1/privado/datasets")
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert r.headers["content-type"] == "application/problem+json"


@pytest.mark.parametrize(
    "query",
    [
        {"channel": "private"},
        {"limit": 101},
        {"grupo": "J"},
        {"release_id": "bad"},
        {"cursor": "x" * 2049},
    ],
)
def test_parametros_invalidos(client, query):
    r = client.get("/v1/datasets/any/datos", params=query)
    assert r.status_code == 400


def test_decimal_ceros_nulos_y_openapi(client):
    payload = {
        "expediente": 1,
        "anio": 2025,
        "grupo": "TEC",
        "en_piloto": True,
        "currency": "USD",
        "resource_id": str(uuid4()),
        "silver_sha256": "a" * 64,
        "silver_edition_id": str(uuid4()),
        "source_execution_id": str(uuid4()),
    }
    for i in range(25):
        payload[f"account{i}"] = "0.000000" if i else None
        payload[f"account{i}_status"] = "observed" if i else "missing"
    for key in ["liquidity", "working_capital", "leverage", "net_margin"]:
        payload[key] = None
        payload[key + "_reason"] = (
            "denominator_zero" if key != "working_capital" else "component_missing"
        )
    body = json.loads(financial(payload).model_dump_json())
    assert body["cuentas"]["account1"]["value"] == "0.000000"
    assert body["cuentas"]["account0"]["value"] is None
    schema = client.get("/openapi.json").json()
    private = schema["paths"]["/v1/privado/datasets"]["get"]
    assert private["security"] == [{"PrivateReleaseReader": []}]
    public = schema["paths"]["/v1/datasets"]["get"]
    assert not public.get("security")
    assert "FinancialRecord" in schema["components"]["schemas"]


def test_contrato_generado_versionado():
    path = Path(__file__).resolve().parents[1] / f"contracts/openapi-v{app.version}.json"
    if not path.exists():
        pytest.fail("Falta contrato OpenAPI generado y versionado")
    assert json.loads(path.read_text()) == app.openapi()
