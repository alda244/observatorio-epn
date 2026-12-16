"""Lectura histórica individual: contrato privado aditivo, sin BD en estos fixtures."""

from uuid import uuid4

from fastapi.testclient import TestClient

from api.main import app
from api.releases import repository


def test_historia_individual_requiere_autenticacion_y_periodo():
    with TestClient(app) as client:
        response = client.get(
            "/v1/privado/empresas/1/resumen-financiero", params={"periodo": "2017"}
        )
        assert response.status_code == 401
        assert client.get("/v1/empresas/1/resumen-financiero").status_code == 404


def test_historia_individual_usa_release_fuente_y_entidad(monkeypatch):
    monkeypatch.setenv("API_PRIVATE_TOKEN", "x" * 40)
    release = uuid4()

    def page(access, dataset, filters, entity):
        assert access == "private" and dataset == "scvs.history.bi" and entity == 23
        assert filters.periodo == "2017" and filters.release_id == release
        return {
            "release_id": release,
            "generation": 1,
            "dataset_id": dataset,
            "periodo": "2017",
            "poblacion": "cohort2025",
            "total": 1,
            "limit": 1,
            "next_cursor": None,
            "datos": [{"expediente": 23, "anio": 2017, "activos": "0.000000", "patrimonio": None}],
        }, {"kind": "historical_summary"}

    monkeypatch.setattr(repository, "page", page)
    with TestClient(app) as client:
        r = client.get(
            "/v1/privado/empresas/23/resumen-financiero",
            params={"periodo": "2017", "release_id": str(release)},
            headers={"Authorization": "Bearer " + "x" * 40},
        )
        assert r.status_code == 200 and r.json()["datos"][0]["activos"] == "0.000000"
        assert r.headers["X-Release-ID"] == str(release)
        invalid = client.get(
            "/v1/privado/empresas/23/resumen-financiero",
            params={"periodo": "2017", "fuente": "any"},
            headers={"Authorization": "Bearer " + "x" * 40},
        )
        assert invalid.status_code == 400
