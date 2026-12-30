from contextlib import contextmanager
from decimal import Decimal

from fastapi.testclient import TestClient

from api.main import app
from api.routers import bce


def test_pib_requires_auth_and_preserves_precision(monkeypatch):
    class Result:
        def execute(self, statement):
            assert "v_bce_pib_anual" in str(statement)
            return self

        def mappings(self):
            return [
                dict(
                    anio=2025,
                    millones_usd=Decimal("1.000000001"),
                    metodo="suma_trimestral_bruta",
                    fuentes=[],
                )
            ]

    @contextmanager
    def connection():
        yield Result()

    monkeypatch.setattr(bce, "read_only_connection", connection)
    monkeypatch.setenv("API_PRIVATE_TOKEN", "x" * 40)
    path = "/v1/privado/bce/pib-nominal"
    with TestClient(app) as client:
        assert client.get(path).status_code == 401
        response = client.get(path, headers={"Authorization": "Bearer " + "x" * 40})
        assert response.status_code == 200
        assert response.json()[0]["millones_usd"] == "1.000000001"
        assert "no-store" in response.headers["cache-control"]
