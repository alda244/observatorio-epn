import json

import pytest

from etl.procesamiento.tic_projection import (
    backtest,
    eligibility,
    linear,
    project,
    project_series,
)

YEARS = range(2016, 2025)
OLD = {y: "antiguo" for y in range(2016, 2022)} | {y: "nuevo" for y in range(2022, 2025)}


def test_backtest_trains_only_on_years_before_the_target():
    series = {y: 0.1 + 0.02 * (y - 2016) for y in YEARS}
    result = backtest(series)
    for method in result.values():
        for errors in method.values():
            for e in errors:
                assert e["entrenamiento"][1] < e["objetivo"]
                assert e["entrenamiento"][1] - e["entrenamiento"][0] + 1 >= 4
    assert [e["objetivo"] for e in result["lineal"][1]] == [2020, 2021, 2022, 2023, 2024]
    assert [e["objetivo"] for e in result["lineal"][2]] == [2021, 2022, 2023, 2024]
    # una tendencia exactamente lineal se estima sin error con el método lineal
    assert max(e["error_absoluto"] for e in result["lineal"][1]) == pytest.approx(0, abs=1e-12)


def test_missing_years_are_not_treated_as_consecutive():
    series = {2016: 0.2, 2017: 0.3, 2018: 0.4, 2020: 0.6, 2021: 0.7, 2022: 0.8, 2023: 0.9}
    # la recta usa los años reales: 2019 ausente no desplaza la pendiente
    assert linear([2016, 2017, 2018, 2020], [0.2, 0.3, 0.4, 0.6], 2021) == pytest.approx(0.7)
    targets = [e["objetivo"] for e in backtest(series)["ingenuo"][1]]
    assert 2019 not in targets and targets == [2021, 2022, 2023]
    two = [e["objetivo"] for e in backtest(series)["ingenuo"][2]]
    assert two == [2022, 2023]  # desde 2020 y 2021; desde 2018 el objetivo 2020 es h=2


def test_constant_series_projects_the_same_value_with_zero_error():
    result = project({y: 0.4 for y in YEARS}, OLD)
    assert result["proyectable"]
    for method in result["metodos"].values():
        assert method["mae"]["1"] == 0
        assert {e["valor"] for e in method["estimaciones"]} == {0.4}


def test_questionnaire_break_and_saturation_keep_only_history():
    jump = {y: 0.5 + (0.01 if y % 2 else 0) for y in range(2016, 2022)}
    jump |= {2022: 0.2, 2023: 0.21, 2024: 0.2}
    ok, reason = eligibility(jump, OLD)
    assert not ok and reason.startswith("Ruptura")
    saturated = {y: 0.95 + 0.004 * (y - 2016) for y in YEARS}
    ok, reason = eligibility(saturated, OLD)
    assert not ok and reason.startswith("Saturada")
    result = project(jump, OLD)
    assert "metodos" not in result and len(result["observado"]) == 9


def test_insufficient_data_returns_history_and_reason():
    result = project({2022: 0.3, 2023: 0.35, 2024: 0.4}, OLD)
    assert not result["proyectable"] and result["motivo"].startswith("Datos insuficientes")
    assert result["ultimo_anio_observado"] == 2024
    assert project({}, OLD)["ultimo_anio_observado"] is None


def test_bounded_linear_estimate_is_flagged_and_not_recommended():
    rising = {y: 0.05 + 0.11 * (y - 2016) for y in YEARS}
    rising[2024] = 0.89  # la recta supera 1 en 2025
    result = project(rising, OLD)
    assert result["metodos"]["lineal"]["estimaciones"][0]["acotada"]
    assert result["metodo_recomendado"] == "ingenuo"


def test_projection_is_deterministic_and_never_changes_the_observed_values():
    document = {
        "fuente": "INEC",
        "licencia": "CC-BY-4.0",
        "poblacion": "Empresas medianas y grandes",
        "conceptos": {"servicios_nube": {"indicador": "Nube"}},
        "registros": [
            {"concepto": "servicios_nube", "dimension": "total", "anio": y,
             "valor": 0.5 + 0.03 * (y - 2016) - 0.01 * (y % 2), "esquema": OLD[y]}
            for y in YEARS
        ],
    }  # fmt: skip
    first, second = project_series(document), project_series(document)
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    observed = first["conceptos"]["servicios_nube"]["observado"]
    assert [o["valor"] for o in observed] == [r["valor"] for r in document["registros"]]
    assert first["conceptos"]["servicios_nube"]["periodo_proyectado"] == [2025, 2026]
