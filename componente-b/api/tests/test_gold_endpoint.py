from decimal import Decimal

from fastapi.testclient import TestClient

from api.main import app
from api.routers import gold


def test_private_gold_requires_authentication_before_database():
    with TestClient(app) as client:
        response = client.get("/v1/privado/gold/" + "a" * 64 + "/empresas/1/indicadores?anio=2015")
    assert response.status_code == 401


def test_private_gold_serializes_exact_values_without_computation(monkeypatch):
    from contextlib import contextmanager

    monkeypatch.setenv("API_PRIVATE_TOKEN", "x" * 64)
    row = {
        "indicator": "liquidez_corriente",
        "formula_version": "approved",
        "unit": "coefficient",
        "value": Decimal("0.123456789012"),
        "value_exact": "0.12345678901234",
        "status": "calculated",
        "reason": None,
        "operand_ids": ["operand"],
        "artifact_path": "indicador/2015.parquet",
        "artifact_row": 7,
    }

    @contextmanager
    def connection():
        yield object()

    monkeypatch.setattr(gold, "read_only_connection", connection)
    monkeypatch.setattr(gold, "company_indicators", lambda *args: [row])
    with TestClient(app) as client:
        response = client.get(
            "/v1/privado/gold/" + "a" * 64 + "/empresas/1/indicadores?anio=2015",
            headers={"Authorization": "Bearer " + "x" * 64},
        )
    assert response.headers["cache-control"] == "private, no-store"
    assert response.status_code == 200
    actual = response.json()["datos"][0]
    assert actual["value"] == "0.123456789012"
    assert actual["value_exact"] == "0.12345678901234"
    assert actual["operand_ids"] == ["operand"]


def test_gold_route_does_not_add_public_access():
    paths = app.openapi()["paths"]
    assert "/v1/privado/gold/{huella}/empresas/{expediente}/indicadores" in paths
    assert not any(path.startswith("/v1/gold") for path in paths)


def test_cohort_analysis_is_private_and_validates_panel(monkeypatch):
    monkeypatch.setenv("API_PRIVATE_TOKEN", "t" * 64)
    url = "/v1/privado/gold/analisis/cohorte"
    params = dict(anio=2025, concept="ventas", scope="sales_revenue", unit="USD_nominal")
    with TestClient(app) as client:
        assert client.get(url, params=params).status_code == 401
        response = client.get(
            url,
            params={**params, "panel": "inventado"},
            headers={"Authorization": "Bearer " + "t" * 64},
        )
        assert response.status_code == 400


def test_cohort_analysis_preserves_exact_sum_and_provenance(monkeypatch):
    from contextlib import contextmanager

    monkeypatch.setenv("API_PRIVATE_TOKEN", "t" * 64)

    @contextmanager
    def connection():
        yield object()

    monkeypatch.setattr(gold, "read_only_connection", connection)
    monkeypatch.setattr(
        gold, "resolve_release", lambda *args: dict(release_key=7, release_id="a" * 64)
    )
    row = dict(
        categoria_referencia="TEC",
        cohort_companies=3,
        panel_companies=2,
        observed_company_years=2,
        reported_values=2,
        eligible_values=1,
        sum_reported=Decimal("9007199254740993.123456"),
        sum_reported_exact="9007199254740993.1234567",
        sum_eligible=None,
        sum_eligible_exact=None,
        coverage_cohort=Decimal("0.333333333333"),
        coverage_observed=Decimal("0.5"),
        coverage_panel=Decimal("0.5"),
        artifact_path="agregado_cohorte/2025.parquet",
        artifact_row=8,
    )
    monkeypatch.setattr(gold, "cohort_analysis", lambda *args, **kwargs: [row])
    with TestClient(app) as client:
        response = client.get(
            "/v1/privado/gold/analisis/cohorte",
            params=dict(anio=2025, concept="ventas", scope="sales_revenue", unit="USD_nominal"),
            headers={"Authorization": "Bearer " + "t" * 64},
        )
    assert response.status_code == 200
    result = response.json()["datos"][0]
    assert result["sum_reported"] == "9007199254740993.123456"
    assert result["sum_reported_exact"] == row["sum_reported_exact"]
    assert result["artifact_row"] == 8 and result["sum_eligible"] is None
    assert response.headers["cache-control"] == "private, no-store"


def test_public_contract_is_unchanged_from_previous_snapshot():
    import json
    from pathlib import Path

    previous = json.loads((Path(__file__).parents[1] / "contracts/openapi-v1.4.0.json").read_text())
    current = app.openapi()
    for path, operations in previous["paths"].items():
        if path.startswith("/v1/privado/gold"):
            continue
        for method, operation in operations.items():
            now = current["paths"][path][method]
            # Compatible hacia atrás: los parámetros anteriores siguen iguales y los nuevos son
            # opcionales (cambio menor según contracts/README.md); lo demás no cambia.
            before = {(p["name"], p["in"]): p for p in operation.get("parameters", [])}
            after = {(p["name"], p["in"]): p for p in now.get("parameters", [])}
            assert all(after.get(k) == v for k, v in before.items()), path
            assert not any(p.get("required") for k, p in after.items() if k not in before), path
            strip = {k: v for k, v in operation.items() if k != "parameters"}
            assert {k: v for k, v in now.items() if k != "parameters"} == strip, path
    for name, schema in previous["components"]["schemas"].items():
        if not name.startswith("Gold"):
            assert current["components"]["schemas"][name] == schema


def test_gold_pagination_rejects_client_selected_channel_before_database(monkeypatch):
    monkeypatch.setenv("API_PRIVATE_TOKEN", "t" * 64)
    with TestClient(app) as client:
        response = client.get(
            "/v1/privado/gold/datasets/empresa/datos?channel=public",
            headers={"Authorization": "Bearer " + "t" * 64},
        )
    assert response.status_code == 400
