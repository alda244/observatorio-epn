import json

import pytest


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api.main import app
    from api.repositories import open_data

    folder = tmp_path / "sri"
    folder.mkdir()
    (folder / "sri_ventas_2022.csv").write_text("anio\n2022\n")
    (folder / "diccionario.csv").write_text("campo,definicion\n")
    (folder / "metadatos.json").write_text(json.dumps({
        "distribuciones": [{"archivo": "sri_ventas_2022.csv"}], "diccionario": "diccionario.csv",
    }))  # fmt: skip
    (folder / "secreto.csv").write_text("no\n")
    (tmp_path / "catalogo.json").write_text(json.dumps({
        "elegibles": 1, "preparados": 1, "publicados": 0,
        "conjuntos": [
            {"identificador": "sri", "elegible": True, "preparado": True, "publicado": False},
            {"identificador": "cohorte", "elegible": False, "preparado": False,
             "publicado": False},
        ],
    }))  # fmt: skip
    monkeypatch.setattr(open_data, "open_data_dir", lambda: tmp_path)
    open_data._read.cache_clear()
    return TestClient(app)


def test_catalog_lists_states_and_never_claims_publication(client):
    body = client.get("/v1/datos-abiertos").json()
    assert body["publicados"] == 0
    assert body["conjuntos"][0]["metadatos"]["diccionario"] == "diccionario.csv"
    assert "metadatos" not in body["conjuntos"][1]


def test_downloads_only_resources_named_in_metadata(client):
    ok = client.get("/v1/datos-abiertos/sri/sri_ventas_2022.csv")
    assert ok.status_code == 200 and ok.text == "anio\n2022\n"
    assert client.get("/v1/datos-abiertos/sri/diccionario.csv").status_code == 200
    assert (
        client.get("/v1/datos-abiertos/sri/secreto.csv").status_code == 404
    )  # no está en metadatos
    assert client.get("/v1/datos-abiertos/sri/sri_ventas_2021.csv").status_code == 404
    assert client.get("/v1/datos-abiertos/cohorte/datos.csv").status_code == 404
    assert client.get("/v1/datos-abiertos/sri/..%2Fcatalogo.json").status_code in (400, 404)
