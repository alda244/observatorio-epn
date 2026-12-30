from etl.fuentes.openalex_research import DEFINITIONS, queries, summarize
from etl.fuentes.sercop_technology import ai_type


def _group(pairs):
    return {"group_by": [{"key": k, "key_display_name": str(k), "count": v} for k, v in pairs]}


def test_queries_cover_every_definition_with_country_and_years():
    urls = queries()
    assert {f"anual.{k}" for k in DEFINITIONS} <= set(urls)
    assert all("authorships.countries%3AEC" in u and "2015-2025" in u for u in urls.values())


def test_summary_rates_open_access_collaboration_and_ecuadorian_institutions():
    responses = {f"anual.{k}": _group([("2024", 10), ("2025", 20)]) for k in DEFINITIONS}
    responses["anual.total"] = _group([("2024", 1000), ("2025", 2000)])
    responses["ia_estricta.temas"] = _group([("T1", 5)])
    responses["ia_estricta.acceso_abierto"] = _group([("true", 21), ("false", 9)])
    responses["ia_estricta.paises_por_trabajo"] = _group([("1", 18), ("2", 9), ("3", 3)])
    responses["ia_estricta.instituciones"] = {"group_by": [
        {"key": "I1", "key_display_name": "EPN", "count": 7},
        {"key": "I2", "key_display_name": "Foránea", "count": 9},
    ]}  # fmt: skip
    result = summarize(responses, {"I1": "EC", "I2": "ES"})
    assert result["serie"][0]["ia_estricta_por_mil"] == 10.0
    assert result["acceso_abierto"] == 0.7 and result["colaboracion_internacional"] == 0.4
    assert result["instituciones_ecuatorianas"] == [{"institucion": "EPN", "trabajos": 7}]


def test_ai_type_separates_object_from_features_and_incidental_mentions():
    flags = ["inteligencia_artificial"]
    assert ai_type("Servicio de chatbot para atención ciudadana", flags) == "solucion_ia"
    assert ai_type("Suscripción a Scopus con inteligencia artificial", flags) == (
        "base_cientifica_con_ia"
    )
    assert ai_type("Nube con infraestructura GPU para inteligencia artificial", flags) == (
        "infraestructura_para_ia"
    )
    assert ai_type("Mesa de laboratorio modular", flags) == "mencion_incidental"
    assert ai_type("Licencias de software", []) is None
