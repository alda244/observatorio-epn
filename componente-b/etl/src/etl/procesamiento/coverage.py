"""Conciliación de la cobertura financiera de la cohorte con definiciones explícitas.

Una observación anual puede significar cosas distintas; cada una es un conjunto de empresas:

- `fila`: la empresa tiene alguna medida reportada (`status='reported'`) ese año.
- `ventas`: tiene la medida `ventas` (`sales_revenue`) reportada, aunque valga 0.
- `ventas_positivas`: tiene ventas reportadas mayores que 0.

Un cero reportado es un dato; una venta ausente o no reportada no se rellena. La historia completa
se calcula con cada definición sobre los años del panel, que son consecutivos y explícitos.
"""

from __future__ import annotations

from collections.abc import Iterable

DEFINITIONS = {
    "fila": "Alguna medida reportada en el año",
    "ventas": "Medida ventas (sales_revenue) reportada en el año, incluido el valor 0",
    "ventas_positivas": "Ventas reportadas mayores que 0 en el año",
}


def coverage(
    observations: Iterable[tuple[int, int, bool, str | None, float | None]],
    years: range,
) -> dict:
    """Conjuntos y conteos por definición a partir de filas empresa-año.

    Cada observación es `(expediente, anio, tiene_alguna_medida, estado_ventas, valor_ventas)`;
    `estado_ventas` es None cuando no hay fila de ventas ese año."""
    sets: dict[str, dict[int, set[int]]] = {name: {} for name in DEFINITIONS}
    zeros: dict[int, int] = {}
    not_reported: dict[int, int] = {}
    for company, year, any_measure, status, value in observations:
        if year not in years:
            continue
        if any_measure:
            sets["fila"].setdefault(year, set()).add(company)
        if status == "reported" and value is not None:
            sets["ventas"].setdefault(year, set()).add(company)
            if value > 0:
                sets["ventas_positivas"].setdefault(year, set()).add(company)
            elif value == 0:
                zeros[year] = zeros.get(year, 0) + 1
        elif status is not None:
            not_reported[year] = not_reported.get(year, 0) + 1
    complete = {
        name: set.intersection(*(by_year.get(y, set()) for y in years))
        for name, by_year in sets.items()
    }
    first = years[0]
    sales_first = sets["ventas"].get(first, set())
    gaps: dict[int, int] = {}
    gap_companies: set[int] = set()
    by_company: dict[int, set[int]] = {}
    for year, companies in sets["ventas"].items():
        for company in companies:
            by_company.setdefault(company, set()).add(year)
    for company, present in by_company.items():
        for year in range(min(present), max(present) + 1):
            if year not in present:
                gaps[year] = gaps.get(year, 0) + 1
                gap_companies.add(company)
    return {
        "anios": [years[0], years[-1]],
        "definiciones": DEFINITIONS,
        "empresas_por_anio": {
            name: {y: len(by_year.get(y, ())) for y in years} for name, by_year in sets.items()
        },
        "ventas_cero_por_anio": {y: zeros.get(y, 0) for y in years},
        "ventas_no_reportadas_por_anio": {y: not_reported.get(y, 0) for y in years},
        "historia_completa": {name: len(companies) for name, companies in complete.items()},
        "comparacion_historia_completa_fila_vs_ventas_primer_anio": {
            "historia_completa_fila": len(complete["fila"]),
            f"ventas_{first}": len(sales_first),
            "interseccion": len(complete["fila"] & sales_first),
            "solo_historia_completa_fila": len(complete["fila"] - sales_first),
            f"solo_ventas_{first}": len(sales_first - complete["fila"]),
        },
        "huecos_intermedios_ventas": {
            "anios_ausentes": sum(gaps.values()),
            "empresas": len(gap_companies),
            "por_anio": dict(sorted(gaps.items())),
        },
        "_conjuntos": {
            "historia_completa_fila": complete["fila"],
            f"ventas_{first}": sales_first,
        },
    }
