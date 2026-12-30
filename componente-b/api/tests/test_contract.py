"""Contrato público implementado: esquema OpenAPI generado, sin acceso a BD.

No sustituye al futuro contrato compartido de contracts/ADR0003.
"""

from api.main import app


def test_openapi_conserva_rutas_operaciones_y_respuestas_publicas():
    contrato = app.openapi()
    assert contrato["openapi"].startswith("3.1.")
    paths = contrato["paths"]
    listado = paths["/v1/empresas"]["get"]
    detalle = paths["/v1/empresas/{expediente}"]["get"]
    assert listado["operationId"] == "listarEmpresas"
    assert detalle["operationId"] == "obtenerEmpresa"
    assert listado["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/CompanyPage"
    }
    assert detalle["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/CompanyDetail"
    }
    for operacion, codigo in [(listado, "400"), (detalle, "404"), (detalle, "503")]:
        assert "application/problem+json" in operacion["responses"][codigo]["content"]


def test_openapi_conserva_categorias_limites_y_procedencia():
    contrato = app.openapi()
    parametros = {p["name"]: p for p in contrato["paths"]["/v1/empresas"]["get"]["parameters"]}
    assert parametros["limit"]["schema"]["maximum"] == 100
    assert parametros["offset"]["schema"]["minimum"] == 0
    grupos = parametros["grupo"]["schema"]["anyOf"][0]["enum"]
    assert set(grupos) == {"TEC", "G", "C", "M", "K"}
    esquemas = contrato["components"]["schemas"]
    assert {"total", "limit", "offset", "datos"} <= set(esquemas["CompanyPage"]["required"])
    assert {"expediente", "cifras", "ficha"} <= set(esquemas["CompanyDetail"]["required"])
    assert "procedencia" in esquemas["AnnualFigures"]["required"]
    assert {"fuente_url", "fecha_corte"} <= set(esquemas["Provenance"]["required"])


def test_openapi_exposes_registry_pagination_and_company_summaries():
    paths = app.openapi()["paths"]
    records = paths["/v1/privado/empresas/{expediente}/registros/{fuente}"]["get"]
    params = {parameter["name"]: parameter for parameter in records["parameters"]}
    assert params["limite"]["schema"]["maximum"] == 1000
    assert params["desplazamiento"]["schema"]["minimum"] == 0
    assert "/v1/privado/empresas/{expediente}/resumen-fuentes" in paths
