import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.repositories import companies


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_company_listing_preserves_total_and_filters(client, monkeypatch):
    def listing(filters):
        assert filters.group == "TEC"
        assert filters.in_pilot is False
        assert filters.sort == "empleados"
        return 42, []

    monkeypatch.setattr(companies, "list_companies", listing)
    response = client.get(
        "/v1/empresas",
        params={
            "grupo": "TEC",
            "en_piloto": "false",
            "orden": "empleados",
            "offset": 42,
            "limit": 1,
        },
    )
    assert response.status_code == 200
    assert response.json() == {"total": 42, "limit": 1, "offset": 42, "datos": []}


@pytest.mark.parametrize(
    "params", [{"limit": 101}, {"offset": -1}, {"grupo": "X"}, {"nombre": "A"}]
)
def test_invalid_company_parameters_return_problem_json(client, params):
    response = client.get("/v1/empresas", params=params)
    assert response.status_code == 400
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["status"] == 400


def test_operational_routes_are_not_published(client):
    assert client.get("/salud").status_code == 404
    assert client.get("/salud/bd").status_code == 404
    paths = client.get("/openapi.json").json()["paths"]
    assert "/salud" not in paths and "/salud/bd" not in paths


def test_missing_company_returns_problem_json(client, monkeypatch):
    monkeypatch.setattr(companies, "get_company", lambda _: None)
    response = client.get("/v1/empresas/999")
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["detail"] == "No existe una empresa con el expediente 999"


def test_invalid_company_id_returns_problem_json(client):
    response = client.get("/v1/empresas/0")
    assert response.status_code == 400
    assert response.headers["content-type"] == "application/problem+json"


def test_sector_summary_aggregates_divisions_without_individual_data(client, monkeypatch):
    rows = [
        dict(
            sector="G", division_ciiu="G46", anio=2025, empresas=10, con_ventas=9,
            ventas_totales=1000.5, con_web_verificada=4, perfiles_completos=1,
            perfiles_parciales=3, perfiles_ricos=2, perfiles_basicos=1,
            perfiles_sin_elementos=0, identidad_confirmada=1,
            identidad_por_marca=2, identidad_no_confirmada=1, con_logo=2, con_mision=1,
        ),
        dict(
            sector="G", division_ciiu="G47", anio=2025, empresas=5, con_ventas=5,
            ventas_totales=200, con_web_verificada=1, perfiles_completos=0,
            perfiles_parciales=1, perfiles_ricos=1, perfiles_basicos=0,
            perfiles_sin_elementos=1, identidad_confirmada=0,
            identidad_por_marca=1, identidad_no_confirmada=0, con_logo=1, con_mision=0,
        ),
    ]  # fmt: skip
    monkeypatch.setattr(companies, "sector_summary", lambda: rows)
    response = client.get("/v1/empresas/resumen-sectorial")
    assert response.status_code == 200
    (sector,) = response.json()
    assert sector["sector"] == "G" and sector["empresas"] == 15
    assert sector["con_web_verificada"] == 5 and sector["ventas_totales"] == 1200.5
    assert [d["division_ciiu"] for d in sector["divisiones"]] == ["G46", "G47"]
    assert "no implica" in sector["nota"]
    assert (sector["identidad_confirmada"], sector["identidad_por_marca"]) == (1, 3)
    assert "ruc" not in str(sector).lower()


def test_extended_profile_has_no_scvs_contact_and_missing_company_is_404(client, monkeypatch):
    record = dict(
        empresa=dict(ruc="1790000000001", razon_social="X", sector="G"),
        sucursales=[dict(provincia="PICHINCHA", canton="QUITO", total=3, abiertos=2)],
        contratacion_publica=[],
        cifras=[dict(anio=2025, concept="ventas", valor="10.5", status="reported")],
        indicadores=[dict(anio=2025, indicator="autonomia_patrimonial", valor="0.7")],
        comparacion_sectorial={"anio": 2025, "indicadores": []},
        procedencia={"registros": []},
        indicadores_analiticos={"version": "v", "margen_bruto_alternativo": []},
    )
    monkeypatch.setattr(companies, "extended_profile", lambda _: record)
    body = client.get("/v1/empresas/5/ficha-ampliada").json()
    assert set(body) == {
        "empresa", "sucursales", "contratacion_publica", "cifras", "indicadores",
        "comparacion_sectorial", "procedencia", "indicadores_analiticos", "atributos_web",
        "documentos_publicos",
    }  # fmt: skip
    assert "contacto" not in str(body).lower()
    monkeypatch.setattr(companies, "extended_profile", lambda _: None)
    missing = client.get("/v1/empresas/5/ficha-ampliada")
    assert missing.status_code == 404 and missing.json()["status"] == 404


def test_profile_levels_follow_the_published_thresholds():
    full = dict(estado_verificacion="completo")
    rich = dict(estado_verificacion="parcial", descripcion="x", logo="y", telefono="1")
    basic = dict(estado_verificacion="parcial", descripcion="x", mision="m")
    empty = dict(estado_verificacion="sin_evidencia")
    name_only = dict(estado_verificacion="parcial", nombre_comercial="X")
    assert [companies.profile_level(r) for r in (full, rich, basic, name_only, empty)] == [
        "completo", "rico", "basico", "solo_nombre", "sin_evidencia",
    ]  # fmt: skip
    assert companies.profile_elements(rich) == 3 and companies.profile_elements(empty) == 0
    both = dict(descripcion="x", correo_corporativo="a@b.ec", telefono="1")
    assert companies.profile_elements(both) == 2  # el contacto cuenta una sola vez


def test_analytic_indicators_state_each_value_and_detect_summary_statement_gaps(
    tmp_path, monkeypatch
):
    from api.repositories import financial_variants as fv

    (tmp_path / "margen_bruto_alternativo.csv").write_text(
        "expediente,anio,margen_bruto_oficial,estado_oficial,margen_bruto_variante,costo_usado,"
        "motivo,formula,version\n7,2012,,unavailable,0.3,statement,resumen_ausente,f,v1\n"
    )
    (tmp_path / "patrimonio_derivado.csv").write_text(
        "expediente,anio,activo,pasivo,patrimonio_publicado,patrimonio_derivado,evidencia,formula,"
        "version\n7,2015,100,130,0,-30,solo_igualdad_contable,activo - pasivo,v1\n"
    )
    (tmp_path / "empleo_atipico.csv").write_text(
        "expediente,anio,empleados,clase,fuentes,valores_por_fuente,version\n"
        "7,2017,7262,salto_aislado,fuentes_coinciden,,v1\n"
    )
    (tmp_path / "resumen.json").write_text('{"version": "variantes-v1"}')
    monkeypatch.setattr(fv, "financial_variants_dir", lambda: tmp_path)
    figures = [
        dict(anio=2018, concept="costo_ventas_produccion", scope="summary_sales_production_cost",
             valor="0", status="reported"),
        dict(anio=2018, concept="costo_ventas_produccion",
             scope="statement_costo_ventas_produccion", valor="500", status="reported"),
    ]  # fmt: skip
    result = fv.analytic_indicators(7, figures, [])
    assert result["version"] == "variantes-v1"
    assert result["margen_bruto_alternativo"][0]["estado"] == "calculado"
    assert result["margen_bruto_alternativo"][0]["estado_oficial"] == "no_disponible"
    assert result["patrimonio_derivado"][0]["estado"] == "derivado"
    assert result["empleo_atipico"][0]["estado"] == "inconsistente"
    assert result["diferencias_resumen_estado"][0]["diferencia"] == 500
    assert fv.analytic_indicators(99, [], [])["patrimonio_derivado"] == []


def test_zero_net_income_is_flagged_only_with_contradiction_or_unpublished_year():
    from api.repositories.financial_variants import zero_net_income

    def row(year, scope, value):
        return dict(anio=year, concept="x", scope=scope, valor=value, status="reported")

    pairs = {2019: ("0", "-50"), 2014: ("0", "0"), 2023: ("0", "0"), 2024: ("10", "-5")}
    figures = [r for year, (net, exercise) in pairs.items()
               for r in (row(year, "summary_net_result", net),
                         row(year, "summary_exercise_result", exercise))]  # fmt: skip
    flags = zero_net_income(figures, {2014: 0.96, 2023: 0.13})
    assert [(f["anio"], f["motivo"]) for f in flags] == [
        (2014, "ejercicio_sin_publicacion_en_la_fuente"),
        (2019, "contradice_resultado_del_ejercicio"),
    ]  # 2023: un 0 posible y aislado no se marca; 2024 no es 0


def test_territorial_summary_and_data_freshness_expose_only_aggregates(client, monkeypatch):
    rows = [dict(provincia="GUAYAS", empresas=3, con_ventas=3, ventas_totales=10,
                 con_web_verificada=1, identidad_confirmada=1)]  # fmt: skip
    monkeypatch.setattr(companies, "territorial_summary", lambda: rows)
    body = client.get("/v1/empresas/resumen-territorial").json()
    assert body == [{**rows[0], "ventas_totales": 10.0}]
    monkeypatch.setattr(
        companies, "data_freshness", lambda: {"corte_directorio": "2026-12-16", "version_gold": "f"}
    )
    state = client.get("/v1/estado-datos").json()
    assert state["corte_directorio"] == "2026-12-16" and "version_variantes_analiticas" in state


def test_tic_context_filters_aggregates_and_reports_missing_data(client, tmp_path, monkeypatch):
    import json

    from api.repositories import tic

    path = tmp_path / "2024.json"
    path.write_text(json.dumps({
        "edicion": 2024, "licencia": "CC-BY-4.0", "granularidad": "agregado",
        "registros": [
            {"cuadro": "1A", "dimension": "sector", "categoria": "Comercio",
             "indicador": "Con inversión en TIC (%)", "unidad": "proporcion", "valor": 0.43},
            {"cuadro": "1B", "dimension": "tamano", "categoria": "Grande Empresa",
             "indicador": "Con inversión en TIC (%)", "unidad": "proporcion", "valor": 0.7},
        ],
    }))  # fmt: skip
    monkeypatch.setattr(tic, "tic_context_file", lambda: path)
    body = client.get("/v1/contexto/tic", params={"dimension": "sector"}).json()
    assert body["licencia"] == "CC-BY-4.0" and [r["cuadro"] for r in body["registros"]] == ["1A"]
    assert client.get("/v1/contexto/tic", params={"cuadro": "x"}).status_code in (400, 422)
    monkeypatch.setattr(tic, "tic_context_file", lambda: tmp_path / "no.json")
    assert client.get("/v1/contexto/tic").status_code == 503


def test_tic_series_filters_by_concept_and_dimension(client, tmp_path, monkeypatch):
    import json

    from api.repositories import tic

    path = tmp_path / "serie.json"
    path.write_text(json.dumps({"licencia": "CC-BY-4.0", "registros": [
        {"anio": 2016, "concepto": "pagina_web", "dimension": "total", "valor": 0.5},
        {"anio": 2024, "concepto": "pagina_web", "dimension": "sector", "valor": 0.7},
        {"anio": 2024, "concepto": "inversion_tic", "dimension": "total", "valor": 0.45},
    ]}))  # fmt: skip
    monkeypatch.setattr(tic, "tic_series_file", lambda: path)
    body = client.get(
        "/v1/contexto/tic/serie", params={"concepto": "pagina_web", "dimension": "total"}
    ).json()
    assert [r["anio"] for r in body["registros"]] == [2016]
    assert client.get("/v1/contexto/tic/serie", params={"concepto": "X;"}).status_code in (400, 422)


def test_cagr_requires_positive_endpoints_and_at_least_one_year():
    from api.repositories.analytics import _cagr

    assert abs(_cagr(100, 121, 2) - 0.1) < 1e-12
    assert _cagr(0, 50, 3) is None and _cagr(100, -5, 3) is None and _cagr(100, 120, 0) is None


def test_company_evolution_computes_growth_percentile_and_skips_gaps(monkeypatch):
    from api.repositories import analytics

    class Result:
        def __init__(self, value=None, rows=()):
            self.value, self.rows = value, rows

        def scalar(self):
            return self.value

        def all(self):
            return list(self.rows)

    calls = iter([
        Result("G"),
        Result(rows=[(2012, "ventas", "sales_revenue", 100), (2013, "ventas", "sales_revenue", 110),
                     (2015, "ventas", "sales_revenue", 121)]),
        Result(7),
    ])  # fmt: skip

    class Connection:
        def execute(self, *_args, **_kw):
            return next(calls)

    from contextlib import contextmanager

    @contextmanager
    def fake(timeout=None):
        yield Connection()

    monkeypatch.setattr(analytics, "read_only_connection", fake)
    monkeypatch.setattr(
        analytics, "_sales_distribution", lambda _: {("G", 2015): (50.0, 100.0, 121.0, 200.0)}
    )
    data = analytics.company_evolution(1)
    by_year = {p["anio"]: p for p in data["serie"]}
    assert abs(by_year[2013]["variacion_ventas"] - 0.1) < 1e-12
    assert "variacion_ventas" not in by_year[2015]  # 2014 falta: no hay variación interanual
    assert by_year[2015]["percentil_ventas_sector"] == 50.0
    assert data["crecimiento_compuesto"]["ventas"]["desde"] == 2012


def test_peer_size_band_follows_copci_sales_thresholds():
    from api.repositories.companies import size_band

    assert [size_band(v) for v in (None, "0", 100_000, "100000.01", 5_000_000, 5e6 + 1)] == [
        None, None, "micro", "pequena", "mediana", "grande"]  # fmt: skip


def test_public_ranking_rejects_unknown_indicators_and_bounds_pagination(client, monkeypatch):
    from api.repositories import analytics

    monkeypatch.setattr(analytics, "ranking", lambda *a: {"datos": [], "total": 0, "args": a})
    ok = client.get("/v1/empresas/ranking-publico", params={"indicador": "margen_neto"})
    assert ok.status_code == 200
    for params in ({"indicador": "contrasena"}, {"limit": 1000}, {"sector": "X"}, {"anio": 1990}):
        assert client.get("/v1/empresas/ranking-publico", params=params).status_code in (400, 422)


def test_quality_dashboard_reports_missing_board_and_merges_live_profile_state(
    client, tmp_path, monkeypatch
):
    import json

    from api.repositories import quality

    monkeypatch.setattr(quality, "quality_board", lambda: tmp_path / "no.json")
    assert client.get("/v1/calidad").status_code == 503
    board = tmp_path / "tablero.json"
    board.write_text(json.dumps({"secciones": {"financiera": {"datos": {}}}, "nota": "n"}))
    monkeypatch.setattr(quality, "quality_board", lambda: board)
    monkeypatch.setattr(quality, "source_watch_report", lambda: tmp_path / "sin.json")

    class Connection:
        def execute(self, query, *_a):
            class R:
                def mappings(self):
                    return self

                def one(self):
                    return {"verificados": 3, "cohorte": 10}

                def all(self):
                    return [("verificado", 3)]

            return R()

    from contextlib import contextmanager

    @contextmanager
    def fake(timeout=None):
        yield Connection()

    monkeypatch.setattr(quality, "read_only_connection", fake)
    body = client.get("/v1/calidad").json()
    assert body["perfiles_en_vivo"]["verificados"] == 3 and body["vigilancia"] is None


def test_tic_projection_separates_observed_and_estimates(client, tmp_path, monkeypatch):
    import json

    from api.repositories import tic

    path = tmp_path / "proyeccion.json"
    path.write_text(
        json.dumps(
            {
                "fuente": "INEC",
                "limites": "Exploratorio",
                "conceptos": {
                    "servicios_nube": {
                        "proyectable": True,
                        "observado": [{"anio": 2024, "valor": 0.71}],
                        "metodo_recomendado": "ingenuo",
                        "metodos": {"ingenuo": {"estimaciones": [{"anio": 2025, "valor": 0.71}]}},
                    },
                    "banda_ancha_movil": {"proyectable": False, "motivo": "Ruptura"},
                },
            }
        )
    )
    monkeypatch.setattr(tic, "tic_projection_file", lambda: path)
    body = client.get("/v1/contexto/tic/proyeccion", params={"concepto": "servicios_nube"}).json()
    assert list(body["conceptos"]) == ["servicios_nube"] and body["limites"] == "Exploratorio"
    assert body["conceptos"]["servicios_nube"]["observado"][0]["anio"] == 2024
    other = client.get("/v1/contexto/tic/proyeccion").json()["conceptos"]["banda_ancha_movil"]
    assert other == {"proyectable": False, "motivo": "Ruptura"}
    monkeypatch.setattr(tic, "tic_projection_file", lambda: tmp_path / "ausente.json")
    assert client.get("/v1/contexto/tic/proyeccion").status_code == 503


def test_cohort_summaries_are_reused_for_a_minute(monkeypatch):
    from api.repositories import companies as repository

    calls = []
    monkeypatch.setattr(repository, "_read_territorial_summary", lambda: calls.append(1) or [])
    repository._SUMMARIES.clear()
    repository.territorial_summary()
    repository.territorial_summary()
    assert calls == [1]
    clock = repository.time.monotonic() + 61
    monkeypatch.setattr(repository.time, "monotonic", lambda: clock)
    repository.territorial_summary()
    assert calls == [1, 1]
    repository._SUMMARIES.clear()
