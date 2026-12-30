"""Proyección exploratoria de la serie TIC armonizada (ENESEM, INEC).

Dos métodos sencillos y transparentes:

- `ingenuo`: el último valor observado se mantiene.
- `lineal`: recta de mínimos cuadrados sobre los años reales observados (un año ausente no se
  rellena ni se trata como consecutivo).

Ambos se comparan con un backtest de origen móvil: para cada año objetivo se entrena solo con años
anteriores al origen, de modo que no hay fuga temporal. El horizonte se mide en años reales
(objetivo = último año de entrenamiento + h) y solo se evalúa si ese año fue observado.

Una serie se proyecta solo si es comparable y la proyección es informativa: suficientes años,
sin ruptura evidente en el cambio de cuestionario y sin saturación. En otro caso se conserva solo
el histórico con el motivo. Las cifras oficiales no se modifican.
"""

from __future__ import annotations

import statistics

MIN_TRAIN = 4  # años mínimos de entrenamiento en cada corte
MIN_YEARS = MIN_TRAIN + 2  # al menos dos evaluaciones a un año
HORIZONS = (1, 2)
SATURATION = 0.9

# Ámbito que mide cada concepto. Ninguno mide inteligencia artificial ni ciencia de datos.
SCOPES = {
    "inversion_tic": "Inversión en TIC (gasto en tecnología; no mide adopción de IA)",
    "acceso_internet": "Conectividad",
    "banda_ancha_fija": "Conectividad",
    "banda_ancha_movil": "Conectividad",
    "servicios_nube": "Computación en la nube",
    "banca_internet": "Servicios financieros digitales",
    "gobierno_internet": "Gobierno electrónico",
    "pagina_web": "Presencia web",
    "intranet": "Infraestructura de red interna",
    "red_local": "Infraestructura de red interna",
    "venta_internet": "Comercio electrónico",
    "compra_internet": "Comercio electrónico",
    "firma_digital": "Firma electrónica",
}


def _pct(value: float) -> str:
    return f"{value * 100:.1f} %".replace(".", ",")


def _clip(value: float) -> float:
    return min(1.0, max(0.0, value))


def naive(years: list[int], values: list[float], target: int) -> float:
    """Último valor observado antes del objetivo."""
    return values[-1]


def linear(years: list[int], values: list[float], target: int) -> float:
    """Tendencia lineal con años reales, acotada a [0, 1] por ser una proporción."""
    return _clip(linear_unbounded(years, values, target))


def linear_unbounded(years: list[int], values: list[float], target: int) -> float:
    if len(years) < 2:
        raise ValueError("La tendencia lineal requiere al menos dos años")
    mean_x, mean_y = statistics.mean(years), statistics.mean(values)
    spread = sum((x - mean_x) ** 2 for x in years)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(years, values, strict=True)) / spread
    return mean_y + slope * (target - mean_x)


METHODS = {"ingenuo": naive, "lineal": linear}


def backtest(series: dict[int, float], horizons=HORIZONS, min_train=MIN_TRAIN) -> dict:
    """Errores por corte cronológico para cada método y horizonte."""
    years = sorted(series)
    result: dict = {name: {h: [] for h in horizons} for name in METHODS}
    for cut in range(min_train, len(years)):
        train_years = years[:cut]
        train_values = [series[y] for y in train_years]
        for h in horizons:
            target = train_years[-1] + h
            if target not in series:
                continue
            assert max(train_years) < target  # sin fuga temporal
            for name, method in METHODS.items():
                estimate = method(train_years, train_values, target)
                result[name][h].append(
                    {
                        "entrenamiento": [train_years[0], train_years[-1]],
                        "objetivo": target,
                        "estimado": estimate,
                        "observado": series[target],
                        "error_absoluto": abs(estimate - series[target]),
                    }
                )
    return result


def eligibility(series: dict[int, float], schemes: dict[int, str]) -> tuple[bool, str]:
    """Si la serie admite proyección y, si no, el motivo."""
    years = sorted(series)
    if len(years) < MIN_YEARS:
        return False, f"Datos insuficientes: {len(years)} años (mínimo {MIN_YEARS})."
    if len(set(series.values())) == 1:
        return True, "Serie constante: ambos métodos estiman el mismo valor."
    if min(series.values()) >= SATURATION:
        return False, (
            f"Saturada: todos los años superan el {_pct(SATURATION)}; una tendencia no es "
            "informativa cerca del techo."
        )
    changes = []
    breaks = []
    for before, after in zip(years, years[1:], strict=False):
        if after - before != 1:
            continue
        delta = abs(series[after] - series[before])
        (breaks if schemes.get(before) != schemes.get(after) else changes).append(delta)
    if breaks and changes and max(breaks) > max(changes):
        return False, (
            f"Ruptura en el cambio de cuestionario: {_pct(max(breaks))} frente a un cambio "
            f"interanual máximo de {_pct(max(changes))} dentro del mismo cuestionario."
        )
    return True, "Comparable: misma unidad, población objetivo y frecuencia; sin ruptura evidente."


def _estimates(name, method, years, series) -> list[dict]:
    values = [series[y] for y in years]
    estimates = []
    for h in HORIZONS:
        target = years[-1] + h
        value = method(years, values, target)
        raw = linear_unbounded(years, values, target) if name == "lineal" else value
        estimates.append({"anio": target, "horizonte": h, "valor": value, "acotada": raw != value})
    return estimates


def project(series: dict[int, float], schemes: dict[int, str]) -> dict:
    """Histórico, evaluación y, si la serie es apta, estimaciones de cada método."""
    years = sorted(series)
    eligible, reason = eligibility(series, schemes)
    result = {
        "observado": [{"anio": y, "valor": series[y], "esquema": schemes.get(y)} for y in years],
        "ultimo_anio_observado": years[-1] if years else None,
        "proyectable": eligible,
        "motivo": reason,
    }
    if not eligible:
        return result
    evaluation = backtest(series)
    methods = {}
    for name, method in METHODS.items():
        by_h = evaluation[name]
        methods[name] = {
            "mae": {
                str(h): statistics.mean(e["error_absoluto"] for e in by_h[h]) if by_h[h] else None
                for h in HORIZONS
            },
            "error_maximo": {
                str(h): max(e["error_absoluto"] for e in by_h[h]) if by_h[h] else None
                for h in HORIZONS
            },
            "evaluaciones": {str(h): len(by_h[h]) for h in HORIZONS},
            "errores_por_corte": {str(h): by_h[h] for h in HORIZONS},
            "estimaciones": _estimates(name, method, years, series),
        }
    # Un método cuya estimación quedó recortada en 0 o 1 extrapola fuera del rango posible y no
    # se recomienda.
    mae = {name: m["mae"]["1"] for name, m in methods.items()}
    usable = [n for n in METHODS if not any(e["acotada"] for e in methods[n]["estimaciones"])]
    best = min(usable or list(METHODS), key=lambda name: (mae[name], name != "ingenuo"))
    result.update(
        metodos=methods,
        metodo_recomendado=best,
        periodo_proyectado=[years[-1] + 1, years[-1] + max(HORIZONS)],
        caracter="exploratorio",
    )
    return result


def project_series(document: dict) -> dict:
    """Proyección por concepto del total nacional de `serie.json`."""
    concepts = {}
    for key, meta in document["conceptos"].items():
        rows = [
            r for r in document["registros"] if r["concepto"] == key and r["dimension"] == "total"
        ]
        series = {r["anio"]: r["valor"] for r in rows}
        schemes = {r["anio"]: r["esquema"] for r in rows}
        concepts[key] = {
            "indicador": meta["indicador"],
            "ambito_tecnologico": SCOPES.get(key, "Sin clasificar"),
            **project(series, schemes),
        }
    return {
        "fuente": document["fuente"],
        "licencia": document["licencia"],
        "poblacion": document["poblacion"],
        "unidad": "Proporción expandida de empresas",
        "desagregacion": "Total nacional (los sectores tienen más ruido y no se proyectan)",
        "metodos": {
            "ingenuo": "Último valor observado.",
            "lineal": "Mínimos cuadrados sobre los años reales, acotado a [0, 1].",
        },
        "evaluacion": (
            f"Origen móvil con al menos {MIN_TRAIN} años de entrenamiento; horizontes "
            f"{', '.join(str(h) for h in HORIZONS)} años; error absoluto medio en puntos de "
            "proporción. Método recomendado: el de menor error a un año (empate: ingenuo)."
        ),
        "limites": (
            "Ejercicio exploratorio: nueve años y pocas evaluaciones por horizonte. El marco "
            "muestral cambia cada año y en 2022 cambió el cuestionario. Las estimaciones no son "
            "cifras oficiales ni sustituyen a una nueva edición de la encuesta."
        ),
        "vacio_ia": (
            "Ninguna edición 2016–2024 del módulo TIC incluye preguntas sobre inteligencia "
            "artificial, macrodatos o ciencia de datos; no hay serie oficial para proyectarlas."
        ),
        "conceptos": concepts,
    }
