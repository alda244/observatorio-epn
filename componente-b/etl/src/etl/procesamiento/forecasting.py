"""Evaluación de modelos de pronóstico por serie, con validación temporal y sin fuga.

Series anuales (pocos puntos, con años ausentes): ingenuo, deriva, tendencia lineal, deriva
amortiguada (φ = 0,8) y, para proporciones, tendencia lineal en escala logit. Series mensuales:
ingenuo estacional, ingenuo estacional con crecimiento interanual y Holt-Winters aditivo sobre
logaritmos (parámetros por mínima suma de errores en el entrenamiento).

Validación de origen móvil: en cada corte se entrena solo con observaciones anteriores. Métricas
por horizonte: MAE, RMSE, MASE (escala: error del ingenuo, o del ingenuo estacional en series
mensuales, dentro de la serie) y, en mensuales, MAPE. Un modelo se recomienda solo si mejora el
MAE del ingenuo a un paso en al menos 5 %; si no, se recomienda el ingenuo.

Intervalos de predicción empíricos (80 %): deciles 1 y 9 de los errores de la validación en ese
horizonte. Solo se publican con al menos `MIN_ERRORS` errores; con menos no son defendibles, lo
que en la práctica excluye a las series anuales (7 a 11 años) y deja los de la serie mensual.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable

MIN_TRAIN_YEARS = 4
MIN_ERRORS = 8
IMPROVEMENT = 0.05
DAMPING = 0.8


def _ols(xs: list[float], ys: list[float]) -> tuple[float, float]:
    mean_x, mean_y = statistics.fmean(xs), statistics.fmean(ys)
    spread = sum((x - mean_x) ** 2 for x in xs)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / spread
    return mean_y - slope * mean_x, slope


def _drift(years: list[int], values: list[float]) -> float:
    return (values[-1] - values[0]) / (years[-1] - years[0])


def annual_models(proportion: bool) -> dict[str, Callable]:
    def naive(years, values, target):
        return values[-1]

    def drift(years, values, target):
        return values[-1] + _drift(years, values) * (target - years[-1])

    def linear(years, values, target):
        intercept, slope = _ols(years, values)
        return intercept + slope * target

    def damped(years, values, target):
        steps = target - years[-1]
        return values[-1] + _drift(years, values) * sum(DAMPING**i for i in range(1, steps + 1))

    models = {"ingenuo": naive, "deriva": drift, "lineal": linear, "deriva_amortiguada": damped}
    if proportion:

        def logit_linear(years, values, target):
            clipped = [min(max(v, 0.005), 0.995) for v in values]
            intercept, slope = _ols(years, [math.log(v / (1 - v)) for v in clipped])
            return 1 / (1 + math.exp(-(intercept + slope * target)))

        models["logit_lineal"] = logit_linear
        bounded = {}
        for name, model in models.items():
            bounded[name] = (lambda m: lambda y, v, t: min(1.0, max(0.0, m(y, v, t))))(model)
        return bounded
    return models


def _metrics(errors: list[dict], scale: float | None, relative: bool = False) -> dict:
    if not errors:
        return {"evaluaciones": 0}
    absolute = [abs(e["estimado"] - e["observado"]) for e in errors]
    result = {
        "evaluaciones": len(errors),
        "mae": statistics.fmean(absolute),
        "rmse": math.sqrt(statistics.fmean(a * a for a in absolute)),
        "mase": statistics.fmean(absolute) / scale if scale else None,
    }
    if relative:
        result["mape"] = statistics.fmean(
            a / abs(e["observado"]) for a, e in zip(absolute, errors, strict=True) if e["observado"]
        )
    return result


def _interval(errors: list[dict], point: float, relative: bool) -> list[float] | None:
    if len(errors) < MIN_ERRORS:
        return None
    if relative:
        ratios = sorted(e["observado"] / e["estimado"] for e in errors if e["estimado"])
        low, high = statistics.quantiles(ratios, n=10)[0], statistics.quantiles(ratios, n=10)[-1]
        return [point * low, point * high]
    residuals = sorted(e["observado"] - e["estimado"] for e in errors)
    deciles = statistics.quantiles(residuals, n=10)
    return [point + deciles[0], point + deciles[-1]]


def _recommend(metrics: dict[str, dict], base: str) -> tuple[str, str]:
    base_mae = metrics[base]["1"].get("mae")
    candidates = {n: m["1"]["mae"] for n, m in metrics.items() if m["1"].get("mae") is not None}
    best = min(candidates, key=lambda n: (candidates[n], n != base))
    if best != base and base_mae and candidates[best] <= base_mae * (1 - IMPROVEMENT):
        gain = 1 - candidates[best] / base_mae
        return best, f"Mejora el MAE a un paso del modelo base en {gain:.0%}."
    return base, "Ningún modelo mejora al menos 5 % el MAE a un paso del modelo base."


def _chi2_sf(x: float, k: int) -> float:
    """P(χ²_k > x) por la serie de la función gamma incompleta inferior (sin dependencias)."""
    if x <= 0:
        return 1.0
    a, z = k / 2, x / 2
    term = total = 1 / a
    n = 1
    while term > total * 1e-12 and n < 500:
        term *= z / (a + n)
        total += term
        n += 1
    lower = math.exp(-z + a * math.log(z) - math.lgamma(a)) * total
    return max(0.0, min(1.0, 1 - lower))


def residual_diagnostics(errors: list[dict]) -> dict:
    """Sesgo, autocorrelación de residuos (Ljung-Box) y estabilidad del error en el tiempo para
    los errores a un paso del modelo recomendado. Con menos de 10 residuos no se concluye."""
    residuals = [e["observado"] - e["estimado"] for e in errors]
    n = len(residuals)
    if n < 10:
        return {"residuos": n, "conclusion": "insuficientes residuos para diagnosticar"}
    mean = statistics.fmean(residuals)
    centered = [r - mean for r in residuals]
    denominator = sum(c * c for c in centered) or 1.0
    lags = max(1, min(10, n // 5))
    acf = [sum(centered[i] * centered[i - k] for i in range(k, n)) / denominator
           for k in range(1, lags + 1)]  # fmt: skip
    q = n * (n + 2) * sum(r * r / (n - k) for k, r in enumerate(acf, start=1))
    p_value = _chi2_sf(q, lags)
    half = n // 2
    first, second = (statistics.fmean(abs(r) for r in residuals[:half]),
                     statistics.fmean(abs(r) for r in residuals[half:]))  # fmt: skip
    scale = statistics.fmean(abs(r) for r in residuals) or 1.0
    return {
        "residuos": n,
        "sesgo_relativo": round(mean / scale, 3),
        "autocorrelacion_lag1": round(acf[0], 3),
        "ljung_box": {"rezagos": lags, "q": round(q, 2), "p": round(p_value, 4)},
        "estabilidad_mae_segunda_mitad_sobre_primera": round(second / first, 3) if first else None,
        "conclusion": "residuos sin autocorrelación significativa (p ≥ 0,05)" if p_value >= 0.05
        else "autocorrelación en los residuos: el modelo deja estructura sin capturar",
    }  # fmt: skip


def evaluate_annual(series: dict[int, float], proportion: bool, horizons=(1, 2)) -> dict:
    """Validación de origen móvil, métricas, recomendación y pronóstico con intervalos."""
    years = sorted(series)
    models = annual_models(proportion)
    errors = {n: {h: [] for h in horizons} for n in models}
    for cut in range(MIN_TRAIN_YEARS, len(years)):
        train = years[:cut]
        values = [series[y] for y in train]
        for h in horizons:
            target = train[-1] + h
            if target not in series:
                continue
            for name, model in models.items():
                errors[name][h].append({"origen": train[-1], "objetivo": target,
                                        "estimado": model(train, values, target),
                                        "observado": series[target]})  # fmt: skip
    steps = [abs(series[b] - series[a]) for a, b in zip(years, years[1:], strict=False)
             if b - a == 1]  # fmt: skip
    scale = statistics.fmean(steps) if steps else None
    metrics = {n: {str(h): _metrics(errors[n][h], scale) for h in horizons} for n in models}
    best, reason = _recommend(metrics, "ingenuo")
    values = [series[y] for y in years]
    forecast = []
    for h in horizons:
        point = models[best](years, values, years[-1] + h)
        interval = _interval(errors[best][h], point, relative=False)
        if interval and proportion:
            interval = [max(0.0, interval[0]), min(1.0, interval[1])]
        forecast.append({"periodo": years[-1] + h, "horizonte": h, "valor": point,
                         "intervalo_80": interval})  # fmt: skip
    return {
        "observado": [{"periodo": y, "valor": series[y]} for y in years],
        "modelos": metrics,
        "recomendado": best,
        "motivo_recomendacion": reason,
        "diagnostico_residuos": residual_diagnostics(errors[best][1]),
        "pronostico": forecast,
        "intervalos": "empíricos al 80 % con al menos "
        f"{MIN_ERRORS} errores de validación; sin intervalo si hay menos",
    }


def _holt_winters(values: list[float], alpha: float, beta: float, gamma: float, season=12):
    level = statistics.fmean(values[:season])
    trend = (statistics.fmean(values[season : 2 * season]) - level) / season
    seasonal = [v - level for v in values[:season]]
    sse = 0.0
    for t in range(season, len(values)):
        estimate = level + trend + seasonal[t % season]
        sse += (values[t] - estimate) ** 2
        previous = level
        level = alpha * (values[t] - seasonal[t % season]) + (1 - alpha) * (level + trend)
        trend = beta * (level - previous) + (1 - beta) * trend
        seasonal[t % season] = gamma * (values[t] - level) + (1 - gamma) * seasonal[t % season]
    return level, trend, seasonal, sse


def holt_winters_forecast(values: list[float], horizon: int, season: int = 12) -> list[float]:
    """Holt-Winters aditivo sobre logaritmos con búsqueda en rejilla de los parámetros."""
    logs = [math.log(v) for v in values]
    best = None
    for alpha in (0.1, 0.3, 0.5, 0.7):
        for beta in (0.0, 0.05, 0.15):
            for gamma in (0.05, 0.15, 0.3):
                fitted = _holt_winters(logs, alpha, beta, gamma, season)
                if best is None or fitted[3] < best[3]:
                    best = fitted
    level, trend, seasonal, _ = best
    n = len(logs)
    return [math.exp(level + h * trend + seasonal[(n + h - 1) % season])
            for h in range(1, horizon + 1)]  # fmt: skip


def monthly_models() -> dict[str, Callable]:
    def seasonal_naive(values, horizon):
        return [values[-12 + ((h - 1) % 12)] for h in range(1, horizon + 1)]

    def seasonal_growth(values, horizon):
        growth = statistics.fmean(values[-12 + i] / values[-24 + i] for i in range(12))
        return [values[-12 + ((h - 1) % 12)] * growth ** (1 + (h - 1) // 12)
                for h in range(1, horizon + 1)]  # fmt: skip

    return {"ingenuo_estacional": seasonal_naive, "estacional_con_crecimiento": seasonal_growth,
            "holt_winters_log": holt_winters_forecast}  # fmt: skip


def evaluate_monthly(
    periods: list[str],
    values: list[float],
    horizons=(1, 3, 6, 12),
    origins: int = 36,
    min_train: int = 48,
) -> dict:
    """Validación de origen móvil mensual (últimos `origins` cortes) y pronóstico a 12 meses."""
    models = monthly_models()
    errors = {n: {h: [] for h in horizons} for n in models}
    last_cut = len(values) - 1
    for cut in range(max(min_train, last_cut - origins + 1), last_cut + 1):
        train = values[:cut]
        for name, model in models.items():
            path = model(train, max(horizons))
            for h in horizons:
                if cut + h - 1 < len(values):
                    errors[name][h].append({"origen": periods[cut - 1], "objetivo":
                                            periods[cut + h - 1], "estimado": path[h - 1],
                                            "observado": values[cut + h - 1]})  # fmt: skip
    scale = statistics.fmean(abs(values[t] - values[t - 12]) for t in range(12, len(values)))
    metrics = {n: {str(h): _metrics(errors[n][h], scale, relative=True) for h in horizons}
               for n in models}  # fmt: skip
    best, reason = _recommend(metrics, "ingenuo_estacional")
    path = models[best](values, 12)
    year, month = (int(x) for x in periods[-1].split("-"))
    forecast = []
    for h in range(1, 13):
        month += 1
        if month == 13:
            year, month = year + 1, 1
        nearest = max(x for x in horizons if x <= h)
        forecast.append(
            {
                "periodo": f"{year}-{month:02d}",
                "horizonte": h,
                "valor": path[h - 1],
                "intervalo_80": _interval(errors[best][nearest], path[h - 1], True),
            }
        )
    return {
        "observado": [{"periodo": p, "valor": v} for p, v in zip(periods, values, strict=True)],
        "modelos": metrics,
        "recomendado": best,
        "motivo_recomendacion": reason,
        "diagnostico_residuos": residual_diagnostics(errors[best][1]),
        "pronostico": forecast,
        "intervalos": "empíricos al 80 % (cocientes observado/estimado de la validación en el "
        "horizonte evaluado más cercano)",
    }
