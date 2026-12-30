"""Ecosistema de empresas tecnológicas de la cohorte (CIIU J61, J62, J63 y J582), 2012–2025.

Lee el Gold activo en solo lectura y no recalcula fórmulas oficiales: usa medidas conciliadas
(`ventas`, `empleados`) e indicadores calculados (`margen_neto`, `roa_promedio`,
`crecimiento_ventas`). Añade lo que el Gold no trae:

- Empleo atípico: una empresa-año con al menos 500 empleados declarados y menos de 500 USD de
  ventas por empleado, o con más de 10 veces su mediana de los demás años, se excluye del
  empleo depurado (se informa el total sin depurar). El Gold no se modifica.
- Denominadores nacionales del REEM (INEC, sección J sumada por provincia) para dimensionar la
  cohorte. La sección J incluye edición, cine y radiodifusión (J58–J60), que la cohorte TEC
  excluye salvo J582: la razón cohorte/REEM es una cota inferior de cobertura.
- Participación en la contratación pública tecnológica (SERCOP, CPC por ítem) por RUC.

Sesgo de selección: la cohorte son las empresas del ranking SCVS 2025 con esos CIIU (todas las
de la categoría, sin umbral de ventas). Solo sociedades supervisadas que siguen activas en 2025:
los años anteriores omiten a las que cerraron, así que el crecimiento histórico del número de
empresas y de sus ventas está sobreestimado y no equivale al del sector.
"""

from __future__ import annotations

import re
import statistics
from collections import defaultdict

SUBSECTORS = {
    "J61": "Telecomunicaciones",
    "J62": "Programación y consultoría informática",
    "J63": "Servicios de información",
    "J58": "Edición de programas informáticos (J582)",
}
RUC = re.compile(r"(\d{13})")
EMPLOYEES_MIN = 500
SALES_PER_EMPLOYEE_MIN = 500
JUMP = 10


def atypical_employment(rows: list[dict]) -> set[tuple[int, int]]:
    """(expediente, año) con empleo declarado atípico según la regla del módulo."""
    by_company: dict[int, dict[int, dict]] = defaultdict(dict)
    for row in rows:
        by_company[row["expediente"]][row["anio"]] = row
    flagged = set()
    for company, years in by_company.items():
        for year, row in years.items():
            employees = row.get("empleados")
            if not employees or employees < EMPLOYEES_MIN:
                continue
            sales = row.get("ventas") or 0
            others = [r["empleados"] for y, r in years.items() if y != year and r.get("empleados")]
            jump = bool(others) and employees > JUMP * statistics.median(others)
            if sales / employees < SALES_PER_EMPLOYEE_MIN or jump:
                flagged.add((company, year))
    return flagged


def _median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 4) if values else None


def yearly_series(rows: list[dict], indicators: dict, flagged: set) -> list[dict]:
    """Serie anual de la cohorte TEC: empresas, ventas, empleo (bruto y depurado) y medianas."""
    by_year: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        by_year[row["anio"]].append(row)
    series = []
    for year in sorted(by_year):
        group = by_year[year]
        reported = [r["ventas"] for r in group if r.get("ventas") is not None]
        sales = sorted((v for v in reported if v > 0), reverse=True)
        employment = [r for r in group if r.get("empleados")]
        clean = [r for r in employment if (r["expediente"], year) not in flagged]
        total = sum(sales)
        series.append({
            "anio": year,
            "empresas_con_ventas": len(reported),
            "ventas_totales_usd": round(total, 2),
            "mediana_ventas_positivas_usd": _median(sales),
            "cr4": round(sum(sales[:4]) / total, 4) if total else None,
            "empleo_declarado": round(sum(r["empleados"] for r in employment)),
            "empleo_depurado": round(sum(r["empleados"] for r in clean)),
            "empresas_con_empleo": len(employment),
            "empleo_atipico_excluido": len(employment) - len(clean),
            "mediana_empleados": _median([r["empleados"] for r in clean]),
            **{f"mediana_{k}": _median(indicators.get((year, k), [])) for k in
               ("margen_neto", "roa_promedio", "crecimiento_ventas")},
        })  # fmt: skip
    return series


def procurement_share(processes: list[dict], cohort: dict[str, str]) -> list[dict]:
    """Procesos tecnológicos y monto adjudicado con al menos un proveedor de la cohorte.

    `cohort` asocia RUC con categoría (TEC, G, C, M, K). El monto de un proceso con varios
    proveedores se atribuye entero; los procesos con contrato atípico usan solo la adjudicación."""
    by_year: dict[int, dict] = defaultdict(lambda: defaultdict(float))
    for process in processes:
        year, amount = process["anio"], float(process["monto_adjudicado"])
        groups = {cohort.get(m[1]) for s in process["proveedores"] if (m := RUC.search(s))}
        groups.discard(None)
        entry = by_year[year]
        entry["procesos"] += 1
        entry["monto"] += amount
        if groups:
            entry["procesos_cohorte"] += 1
            entry["monto_cohorte"] += amount
        if "TEC" in groups:
            entry["procesos_tec"] += 1
            entry["monto_tec"] += amount
    return [
        {
            "anio": year,
            "procesos_tecnologicos": int(v["procesos"]),
            "procesos_con_empresa_de_la_cohorte": int(v["procesos_cohorte"]),
            "procesos_con_empresa_tec": int(v["procesos_tec"]),
            "participacion_monto_cohorte": round(v["monto_cohorte"] / v["monto"], 4)
            if v["monto"]
            else None,
            "participacion_monto_tec": round(v["monto_tec"] / v["monto"], 4)
            if v["monto"]
            else None,
        }
        for year, v in sorted(by_year.items())
    ]
