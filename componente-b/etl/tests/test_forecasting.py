import math

from etl.procesamiento.forecasting import (
    annual_models,
    evaluate_annual,
    evaluate_monthly,
    holt_winters_forecast,
)


def test_annual_models_respect_gaps_and_proportion_bounds():
    models = annual_models(proportion=True)
    years, values = [2014, 2015, 2020], [0.2, 0.3, 0.8]
    assert models["ingenuo"](years, values, 2022) == 0.8
    assert math.isclose(models["deriva"](years, values, 2022), 0.8 + 0.1 * 2)
    assert models["lineal"](years, [0.5, 0.9, 0.99], 2040) == 1.0  # acotado
    assert 0 < models["logit_lineal"](years, values, 2030) < 1


def test_annual_evaluation_has_no_leakage_and_withholds_weak_intervals():
    series = {2014 + i: 0.30 + 0.05 * i for i in range(10) if i != 7}  # sin 2021
    result = evaluate_annual(series, proportion=True)
    for model in result["modelos"].values():
        assert model["1"]["evaluaciones"] >= 4
    assert result["recomendado"] in ("deriva", "lineal", "logit_lineal")
    assert all(p["intervalo_80"] is None for p in result["pronostico"])  # < 8 errores
    steps = [100.0, 100.0, 140.0, 140.0, 140.0, 90.0, 90.0, 90.0]  # saltos persistentes
    walk = evaluate_annual({2015 + i: v for i, v in enumerate(steps)}, proportion=False)
    assert walk["recomendado"] == "ingenuo"  # nada mejora 5 % al modelo base


def test_monthly_evaluation_prefers_models_that_capture_trend_and_season():
    periods, values = [], []
    for t in range(96):
        periods.append(f"{2017 + t // 12}-{t % 12 + 1:02d}")
        values.append(100 * 1.01**t * (1.3 if t % 12 == 11 else 1.0))
    result = evaluate_monthly(periods, values)
    assert result["recomendado"] != "ingenuo_estacional"
    assert result["modelos"]["ingenuo_estacional"]["12"]["evaluaciones"] == 25
    first = result["pronostico"][0]
    assert first["periodo"] == "2025-01" and first["intervalo_80"] is not None
    assert first["intervalo_80"][0] <= first["valor"] <= first["intervalo_80"][1]
    assert len(holt_winters_forecast(values, 12)) == 12


def test_residual_diagnostics_detect_autocorrelation_and_need_ten_residuals():
    from etl.procesamiento.forecasting import _chi2_sf, residual_diagnostics

    assert abs(_chi2_sf(3.841, 1) - 0.05) < 0.001 and abs(_chi2_sf(5.991, 2) - 0.05) < 0.001
    import random

    rng = random.Random(7)
    noise = [rng.gauss(0, 1) for _ in range(40)]
    white = residual_diagnostics([{"observado": e, "estimado": 0.0} for e in noise])
    assert white["ljung_box"]["p"] > 0.05
    trend = residual_diagnostics([{"observado": i, "estimado": 0.0} for i in range(20)])
    assert (
        trend["ljung_box"]["p"] < 0.05 and "autocorrelación en los residuos" in trend["conclusion"]
    )
    assert residual_diagnostics([{"observado": 1, "estimado": 0}] * 5)["residuos"] == 5
