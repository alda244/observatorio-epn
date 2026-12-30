"""Índices compuestos exploratorios de madurez digital, solo dentro de poblaciones comparables.

Sigue el «Handbook on Constructing Composite Indicators» (OCDE y JRC, 2008): selección por
dimensiones, normalización mín–máx entre unidades, agregación aritmética y análisis de
sensibilidad a la ponderación. Se calculan tres esquemas (pesos iguales por indicador, pesos
iguales por dimensión, como en el DESI de la Unión Europea, y pesos del primer componente
principal) y 1.000 ponderaciones aleatorias de las dimensiones (Dirichlet uniforme) para
obtener la banda de rangos de cada unidad. Una unidad con algún indicador faltante se excluye:
no se imputa. Nunca se combinan poblaciones distintas (empresas, hogares, municipios).
"""

from __future__ import annotations

import random
import statistics

import numpy as np


def normalize(units: dict[str, dict[str, float]], invert: set[str]) -> dict[str, dict[str, float]]:
    indicators = sorted({k for values in units.values() for k in values})
    complete = {u: v for u, v in units.items() if all(v.get(k) is not None for k in indicators)}
    result = {u: {} for u in complete}
    for key in indicators:
        values = [complete[u][key] for u in complete]
        low, high = min(values), max(values)
        for unit in complete:
            score = (complete[unit][key] - low) / (high - low) if high > low else 0.5
            result[unit][key] = 1 - score if key in invert else score
    return result


def _ranks(scores: dict[str, float]) -> dict[str, int]:
    ordered = sorted(scores, key=lambda u: -scores[u])
    return {u: i + 1 for i, u in enumerate(ordered)}


def _spearman(a: dict[str, int], b: dict[str, int]) -> float:
    n = len(a)
    if n < 3:
        return 1.0
    return round(1 - 6 * sum((a[u] - b[u]) ** 2 for u in a) / (n * (n * n - 1)), 3)


def build(
    units: dict[str, dict[str, float]],
    dimensions: dict[str, str],
    invert: frozenset[str] = frozenset(),
    draws: int = 1000,
    seed: int = 20261226,
) -> dict:
    """Puntajes, rangos por esquema, correlación de rangos y banda de rangos (percentiles 5–95)."""
    norm = normalize({u: {k: v[k] for k in dimensions if k in v} for u, v in units.items()},
                     set(invert))  # fmt: skip
    names = sorted(norm)
    keys = sorted(dimensions)
    groups = sorted(set(dimensions.values()))
    matrix = np.array([[norm[u][k] for k in keys] for u in names])
    by_dim = {u: {g: statistics.fmean(norm[u][k] for k in keys if dimensions[k] == g)
                  for g in groups} for u in names}  # fmt: skip
    schemes = {
        "pesos_iguales_por_indicador": {u: float(matrix[i].mean()) for i, u in enumerate(names)},
        "pesos_iguales_por_dimension": {u: statistics.fmean(by_dim[u].values()) for u in names},
    }
    if len(names) > 2:
        centered = matrix - matrix.mean(axis=0)
        _, singular, vt = np.linalg.svd(centered, full_matrices=False)
        loadings = np.abs(vt[0]) / np.abs(vt[0]).sum()
        schemes["primer_componente_principal"] = {u: float(matrix[i] @ loadings)
                                                  for i, u in enumerate(names)}  # fmt: skip
        explained = float(singular[0] ** 2 / (singular**2).sum()) if singular.any() else None
    else:
        loadings, explained = None, None
    ranks = {name: _ranks(scores) for name, scores in schemes.items()}
    rng = random.Random(seed)
    simulated: dict[str, list[int]] = {u: [] for u in names}
    for _ in range(draws):
        raw = [rng.expovariate(1.0) for _ in groups]
        weights = dict(zip(groups, (w / sum(raw) for w in raw), strict=True))
        draw = _ranks({u: sum(weights[g] * by_dim[u][g] for g in groups) for u in names})
        for unit, rank in draw.items():
            simulated[unit].append(rank)
    base = ranks["pesos_iguales_por_dimension"]
    return {
        "unidades": [
            {"unidad": u, "puntaje": round(schemes["pesos_iguales_por_dimension"][u], 4),
             "rango": base[u], "por_dimension": {g: round(v, 4) for g, v in by_dim[u].items()},
             "rangos_por_esquema": {s: ranks[s][u] for s in ranks},
             "banda_de_rango_90": [int(np.percentile(simulated[u], 5)),
                                   int(np.percentile(simulated[u], 95))]}
            for u in sorted(names, key=lambda u: base[u])
        ],
        "excluidas_por_faltantes": sorted(set(units) - set(names)),
        "dimensiones": {g: [k for k in keys if dimensions[k] == g] for g in groups},
        "invertidos": sorted(invert),
        "correlacion_de_rangos": {f"{a} ~ {b}": _spearman(ranks[a], ranks[b])
                                  for i, a in enumerate(ranks) for b in list(ranks)[i + 1:]},
        "varianza_primer_componente": round(explained, 3) if explained is not None else None,
        "pesos_componente_principal": {k: round(float(w), 3) for k, w in zip(keys, loadings,
                                       strict=True)} if loadings is not None else None,
    }  # fmt: skip
