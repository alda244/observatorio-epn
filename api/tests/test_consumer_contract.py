"""Contrato que consume el Componente A, verificado desde B (sin modificar `rag/` ni `contracts/`).

A espera, para `GET /empresas` y `GET /empresas/{expediente}`, los campos que usa
`rag/src/rag/cliente_b`: expediente, nombre, ciudad, ciiu, provincia, grupo y ventas (los demás
los convierte solo si existen). La primera prueba revisa el esquema OpenAPI sin red. La segunda
(opt-in, `CONSUMER_LIVE=1`) consulta el API local con las preguntas «actividad y lugar» del
prototipo de A. La tercera (también opt-in) recorre todas las rutas públicas sin parámetros de
ruta abiertos, más las de una empresa y un sector, contra la base real: detecta errores de SQL que
las pruebas con conexiones simuladas no ven. Ninguna es una integración en vivo con A: A aún no
tiene cliente HTTP."""

import json
import os
import urllib.parse
import urllib.request

import pytest

REQUIRED = {"expediente", "nombre", "ciudad", "ciiu", "provincia", "grupo", "ventas"}
OPTIONAL_IN_A = {"empleados", "activo", "patrimonio", "utilidad_neta", "ingreso_total",
                 "es_holding", "alerta_empleados", "en_top50_tec"}  # fmt: skip
# Preguntas P21–P24 de rag/evaluacion/preguntas_prototipo.json con la provincia de la ciudad.
EXAMPLES = [
    ("P21", "J", "AMBATO", "TUNGURAHUA", "J"),
    ("P22", "J", "CUENCA", "AZUAY", "J62"),
    ("P23", "J", "LOJA", "LOJA", "J61"),
    ("P24", "G", "QUITO", "PICHINCHA", "G4711"),
]


def _properties(schema: dict, components: dict) -> set[str]:
    if "$ref" in schema:
        schema = components[schema["$ref"].rsplit("/", 1)[-1]]
    return set(schema.get("properties", {}))


def test_openapi_exposes_the_fields_component_a_uses():
    from api.main import app

    spec = app.openapi()
    components = spec["components"]["schemas"]
    page = spec["paths"]["/v1/empresas"]["get"]["responses"]["200"]["content"]
    items = components[page["application/json"]["schema"]["$ref"].rsplit("/", 1)[-1]]
    summary = _properties(items["properties"]["datos"]["items"], components)
    detail = spec["paths"]["/v1/empresas/{expediente}"]["get"]["responses"]["200"]["content"]
    detail_fields = _properties(detail["application/json"]["schema"], components)
    assert REQUIRED <= summary, REQUIRED - summary
    assert REQUIRED <= detail_fields, REQUIRED - detail_fields
    # Campos opcionales para A que B no expone hoy en el listado (informativo, no falla).
    missing_optional = OPTIONAL_IN_A - summary
    assert missing_optional  # documentado en MB-49: A los trata como opcionales


@pytest.mark.parametrize(("question", "section", "city", "province", "ciiu"), EXAMPLES)
def test_live_api_answers_component_a_examples(question, section, city, province, ciiu):
    if os.getenv("CONSUMER_LIVE") != "1":
        pytest.skip("Opt-in: requiere el API local en 127.0.0.1:8001")
    found = []
    for offset in range(0, 1000, 100):
        query = urllib.parse.urlencode(
            {"seccion_ciiu": section, "provincia": province, "limit": 100, "offset": offset}
        )
        with urllib.request.urlopen(f"http://127.0.0.1:8001/v1/empresas?{query}") as response:
            page = json.load(response)
        found += [r for r in page["datos"] if r["ciudad"] == city and r["ciiu"].startswith(ciiu)]
        if offset + 100 >= page["total"]:
            break
    assert found, f"{question}: sin empresas {ciiu} en {city}"
    assert all(REQUIRED <= set(r) for r in found)


def test_live_public_routes_answer_against_the_real_database():
    if os.getenv("CONSUMER_LIVE") != "1":
        pytest.skip("Opt-in: requiere el API local en 127.0.0.1:8001")
    import urllib.error

    def get(path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:8001{path}", timeout=60) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    spec = get("/openapi.json")[1]
    company = get("/v1/empresas?limit=1")[1]["datos"][0]["expediente"]
    checked, failures = 0, []
    for path in sorted(spec["paths"]):
        url = path.replace("{expediente}", str(company)).replace("{sector}", "TEC")
        if path.startswith("/v1/privado") or "{" in url:
            continue
        status, body = get(url)
        checked += 1
        # El canal público de versiones aún no tiene conjuntos publicados (decisión conjunta).
        unpublished = status == 404 and body.get("title") == "Error de release"
        if status != 200 and not unpublished:
            failures.append((url, status, body.get("detail")))
    assert checked >= 25 and not failures, failures
