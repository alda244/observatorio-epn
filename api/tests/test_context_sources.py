import json

import pytest


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api.main import app
    from api.repositories import tic

    cities = {
        "unidad": "Gobierno autónomo descentralizado municipal (cantón)",
        "ediciones": {"2024": {"gad_publicados": 221}, "2025": {"gad_publicados": 221}},
        "internet_cantones": [
            {"anio": 2024, "codigo_canton": "0101", "hogares_internet": 0.83},
            {"anio": 2025, "codigo_canton": "0101", "hogares_internet": 0.85},
        ],
    }
    registries = {"licencia": "CC-BY-4.0", "mercados_en_linea": {"sociedades": 24}}
    patents = {"unidad": "Solicitudes presentadas (no concesiones)", "anios": {"2021": {}}}
    procurement = {"anios": [{"anio": 2024, "procesos_tecnologicos": 6445}]}
    ecosystem = {"poblacion": "Empresas del ranking SCVS 2025", "serie": [{"anio": 2025}]}
    forecasting = {"series": {"sri.total_ventas_mensual": {"recomendado": "holt_winters_log"}}}
    government = {"instantanea": "2026-12-26", "nacional": {"tramites": 9397}}
    ai = {"dimensiones": {"adopcion": {"disponible": False}}}
    business = {"permanencia": {"salidas_observables_desde": 2018}}
    acti = {"periodo": "2012–2014", "tablas": {"gasto_acti": []}}
    findings = {"hallazgos": [{"id": "innovacion", "advertencia": "Línea base"}]}
    household = {
        "unidades": {"hogares_internet": {"unidad": "hogares"}},
        "ediciones": {"2025": {"indicadores": {"hogares_internet": {}, "celular_activado": {}}}},
        "serie_historica_publicada": [{"indicador": "hogares_internet", "anio": 2019}],
    }
    files = {}
    for name, content in (("cities", cities), ("registries", registries),
                          ("household", household), ("patents", patents),
                          ("procurement", procurement), ("ecosystem", ecosystem),
                          ("forecasting", forecasting), ("government", government),
                          ("ai", ai), ("business", business),
                          ("acti", acti), ("findings", findings)):  # fmt: skip
        files[name] = tmp_path / f"{name}.json"
        files[name].write_text(json.dumps(content), encoding="utf-8")
    monkeypatch.setattr(tic, "smart_cities_file", lambda: files["cities"])
    monkeypatch.setattr(tic, "digital_registries_file", lambda: files["registries"])
    monkeypatch.setattr(tic, "household_tic_file", lambda: files["household"])
    monkeypatch.setattr(tic, "industrial_property_file", lambda: files["patents"])
    monkeypatch.setattr(tic, "technology_procurement_file", lambda: files["procurement"])
    monkeypatch.setattr(tic, "technology_ecosystem_file", lambda: files["ecosystem"])
    monkeypatch.setattr(tic, "forecasting_file", lambda: files["forecasting"])
    monkeypatch.setattr(tic, "digital_government_file", lambda: files["government"])
    monkeypatch.setattr(tic, "ai_observatory_file", lambda: files["ai"])
    monkeypatch.setattr(tic, "business_intelligence_file", lambda: files["business"])
    monkeypatch.setattr(tic, "innovation_survey_file", lambda: files["acti"])
    monkeypatch.setattr(tic, "key_findings_file", lambda: files["findings"])
    tic._load.cache_clear()
    return TestClient(app)


def test_smart_cities_filters_editions_and_cantons_by_year(client):
    body = client.get("/v1/contexto/tic/ciudades-inteligentes").json()
    assert set(body["ediciones"]) == {"2024", "2025"} and len(body["internet_cantones"]) == 2
    year = client.get("/v1/contexto/tic/ciudades-inteligentes", params={"anio": 2025}).json()
    assert list(year["ediciones"]) == ["2025"]
    assert [r["anio"] for r in year["internet_cantones"]] == [2025]
    missing = client.get("/v1/contexto/tic/ciudades-inteligentes", params={"anio": 2021})
    assert missing.status_code == 404
    assert client.get("/v1/contexto/tic/ciudades-inteligentes?anio=2019").status_code == 400


def test_digital_registries_and_household_filters(client):
    assert client.get("/v1/contexto/economia-digital").json()["mercados_en_linea"] == {
        "sociedades": 24
    }
    body = client.get(
        "/v1/contexto/tic/hogares-personas", params={"indicador": "hogares_internet"}
    ).json()
    assert list(body["ediciones"]["2025"]["indicadores"]) == ["hogares_internet"]
    patents = client.get("/v1/contexto/innovacion/patentes").json()
    assert patents["unidad"].endswith("(no concesiones)")
    procurement = client.get("/v1/contexto/contratacion-tecnologica").json()
    assert procurement["anios"][0]["procesos_tecnologicos"] == 6445
    assert client.get("/v1/empresas/ecosistema-tecnologico").json()["serie"] == [{"anio": 2025}]
    models = client.get("/v1/contexto/proyecciones").json()["series"]
    assert models["sri.total_ventas_mensual"]["recomendado"] == "holt_winters_log"
    assert client.get("/v1/contexto/gobierno-digital").json()["nacional"]["tramites"] == 9397
    ai = client.get("/v1/contexto/inteligencia-artificial").json()
    assert ai["dimensiones"]["adopcion"]["disponible"] is False
    business = client.get("/v1/empresas/inteligencia-empresarial").json()
    assert business["permanencia"]["salidas_observables_desde"] == 2018
    acti = client.get("/v1/contexto/innovacion/actividades").json()
    assert acti["periodo"] == "2012–2014"
    assert client.get("/v1/hallazgos").json()["hallazgos"][0]["advertencia"] == "Línea base"


def test_unprocessed_sources_answer_503(client, monkeypatch, tmp_path):
    from api.repositories import tic

    monkeypatch.setattr(tic, "smart_cities_file", lambda: tmp_path / "ausente.json")
    monkeypatch.setattr(tic, "digital_registries_file", lambda: tmp_path / "ausente.json")
    assert client.get("/v1/contexto/tic/ciudades-inteligentes").status_code == 503
    assert client.get("/v1/contexto/economia-digital").status_code == 503
