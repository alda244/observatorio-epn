"""Inteligencia empresarial descriptiva de la cohorte con control explícito de sesgos.

La cohorte del Observatorio son sociedades del ranking SCVS 2025: todas siguen presentando estados
financieros en 2025 y fueron seleccionadas por tamaño dentro de su sector. Por eso:
- la **permanencia** se mide con los rankings completos de cada año (todas las sociedades que
  presentaron estados financieros), nunca con la cohorte. Salir del ranking no equivale a cerrar:
  puede ser omisión de la declaración, liquidación, fusión o cambio de supervisión. Los rankings
  2012–2017 casi no tienen salidas (menos del 0,25 % anual frente a 2,9–7,3 % desde 2018): parecen
  reconstruidos con las sociedades que seguían existiendo después, así que la permanencia solo se
  mide con salidas desde 2018 y la población de esos años ya incorpora supervivencia;
- la **brecha de selección** compara cada año la cohorte con todas las sociedades del mismo sector
  en el ranking de ese año, con la misma fuente para ambos grupos. La rentabilidad usa el resultado
  del ejercicio y no la utilidad neta: en varios años el ranking publica utilidad neta 0 para
  sociedades con resultado del ejercicio distinto de cero (en 2019, 9.513 de las 14.570 con
  utilidad neta 0 tienen resultado negativo). Un resultado igual a 0 se trata como no publicado, y
  si falta en más de la mitad de las sociedades del grupo no se calcula (así ocurre en 2014);
- el **crecimiento** se presenta en panel balanceado (ventas positivas todos los años de la
  ventana) y no balanceado; la diferencia es el efecto de composición de las entradas;
- las **empresas de alto crecimiento** siguen el Manual Eurostat–OCDE de demografía empresarial
  (2007): al menos 10 empleados al inicio y crecimiento anualizado mayor al 10 % durante tres
  años, medido por empleo y, por separado, por ventas.
Todo es descriptivo y en dólares corrientes; nada permite conclusiones causales.
"""

from __future__ import annotations

import statistics
from collections import defaultdict

SECTIONS = {"G", "C", "M", "K"}
TEC_DIVISIONS = {"J61", "J62", "J63"}
MIN_GROUP = 10
EXITS_OBSERVABLE_FROM = 2018
HIGH_GROWTH = {"empleados_iniciales": 10, "anios": 3, "tasa_anual": 0.10}
# Reglamento al Código Orgánico de la Producción, art. 106: prevalecen las ventas anuales.
SIZE_BANDS = ((100_000, "micro"), (1_000_000, "pequena"), (5_000_000, "mediana"))


def category(ciiu: str | None) -> str | None:
    """Categoría del Observatorio a partir del código CIIU (misma regla que la cohorte)."""
    code = (ciiu or "").strip().upper()
    if code[:3] in TEC_DIVISIONS or code[:4] == "J582":
        return "TEC"
    return code[:1] if code[:1] in SECTIONS else None


def size_band(sales: float | None) -> str | None:
    if sales is None or sales <= 0:
        return None
    return next((name for limit, name in SIZE_BANDS if sales <= limit), "grande")


def quartiles(values: list[float]) -> dict | None:
    """Cuartiles con al menos MIN_GROUP observaciones; con menos no se publica."""
    if len(values) < MIN_GROUP:
        return None
    q1, q2, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return {"n": len(values), "p25": round(q1, 4), "mediana": round(q2, 4), "p75": round(q3, 4)}


def _share(part: int, total: int) -> float | None:
    return round(part / total, 4) if total >= MIN_GROUP else None


def annual_exits(rankings: dict[int, dict[int, tuple]]) -> list[dict]:
    """Sociedades del ranking de un año que no aparecen en el del año siguiente."""
    years = sorted(rankings)
    return [{"anio": year, "sociedades_anio_previo": len(rankings[year - 1]),
             "salen": (out := len(rankings[year - 1].keys() - rankings[year].keys())),
             "tasa_de_salida": round(out / len(rankings[year - 1]), 4)}
            for year in years[1:] if year - 1 in rankings]  # fmt: skip


def permanence(
    rankings: dict[int, dict[int, tuple]],
    horizons=(1, 3, 5),
    observable_from: int = EXITS_OBSERVABLE_FROM,
) -> dict:
    """Permanencia en el ranking: de las sociedades con ventas en t, cuántas vuelven a aparecer
    en t+k; y curva por edad desde la primera aparición. Solo años con salidas observables.

    `rankings`: año → expediente → (categoría, ventas, utilidad_neta)."""
    years = sorted(rankings)
    last = years[-1]
    first_seen: dict[int, int] = {}
    for year in years:
        for company in rankings[year]:
            first_seen.setdefault(company, year)
    by_start: dict[str, list] = defaultdict(list)
    for year in [y for y in years[:-1] if y + 1 >= observable_from]:
        groups: dict[str, list[int]] = defaultdict(list)
        for company, (cat, sales, _) in rankings[year].items():
            if cat and sales and sales > 0:
                groups[cat].append(company)
        for cat, companies in sorted(groups.items()):
            entry = {"anio": year, "sociedades_con_ventas": len(companies)}
            for k in horizons:
                if year + k <= last:
                    present = sum(c in rankings[year + k] for c in companies)
                    entry[f"presentes_t_mas_{k}"] = _share(present, len(companies))
            entry[f"presentes_en_{last}"] = _share(
                sum(c in rankings[last] for c in companies), len(companies)
            )
            by_start[cat].append(entry)
    curves: dict[str, list] = {}
    entrants: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    for year in [y for y in years[1:] if y >= observable_from]:
        for company, (cat, _, _) in rankings[year].items():
            if cat and first_seen[company] == year:
                entrants[cat][year].append(company)
    for cat, cohorts in sorted(entrants.items()):
        curve = []
        for age in range(1, 6):
            eligible = [(y, c) for y, cs in cohorts.items() if y + age <= last for c in cs]
            present = sum(c in rankings[y + age] for y, c in eligible)
            curve.append({"edad": age, "entradas": len(eligible),
                          "presentes": _share(present, len(eligible))})  # fmt: skip
        curves[cat] = curve
    returning = sum(
        1 for company, first in first_seen.items()
        if any(company not in rankings[y] for y in years if y > first)
        and company in rankings[last]
    )  # fmt: skip
    return {
        "salidas_observables_desde": observable_from,
        "salidas_anuales": annual_exits(rankings),
        "por_anio_inicial": dict(by_start),
        "curva_desde_la_entrada": curves,
        "reaparecen_tras_ausencia": returning,
    }


def selection_gap(rankings: dict[int, dict[int, tuple]], cohort: set[int]) -> dict:
    """Cohorte frente a todas las sociedades del mismo sector con ventas en el ranking del año.

    El tercer valor de cada registro es el resultado del ejercicio (None si no se publicó)."""
    result: dict[str, list] = defaultdict(list)
    for year in sorted(rankings):
        groups: dict[str, dict[str, list]] = defaultdict(lambda: {"todas": [], "cohorte": []})
        for company, (cat, sales, profit) in rankings[year].items():
            if cat and sales and sales > 0:
                groups[cat]["todas"].append((sales, profit))
                if company in cohort:
                    groups[cat]["cohorte"].append((sales, profit))
        for cat, group in sorted(groups.items()):
            entry = {"anio": year}
            for name, rows in group.items():
                margins = [p / s for s, p in rows if p is not None]
                usable = len(margins) >= max(MIN_GROUP, len(rows) / 2)
                entry[name] = {
                    "sociedades": len(rows),
                    "con_resultado_publicado": len(margins),
                    "mediana_ventas_usd": round(statistics.median(s for s, _ in rows), 2)
                    if len(rows) >= MIN_GROUP else None,
                    "mediana_margen_resultado": round(statistics.median(margins), 4)
                    if usable else None,
                    "proporcion_con_perdidas": round(sum(m < 0 for m in margins) / len(margins), 4)
                    if usable else None,
                }  # fmt: skip
            total = sum(s for s, _ in group["todas"])
            entry["participacion_cohorte_en_ventas"] = (
                round(sum(s for s, _ in group["cohorte"]) / total, 4) if total else None
            )
            result[cat].append(entry)
    return dict(result)


def _cagr(first: float, last: float, years: int) -> float | None:
    if years < 1 or first <= 0 or last <= 0:
        return None
    return round((last / first) ** (1 / years) - 1, 4)


def balanced_growth(sales: dict[str, dict[int, dict[int, float]]], windows) -> dict:
    """Crecimiento agregado de ventas en panel balanceado y no balanceado por categoría.

    `sales`: categoría → expediente → año → ventas."""
    result: dict[str, list] = {}
    for cat, companies in sorted(sales.items()):
        rows = []
        for start, end in windows:
            span = range(start, end + 1)
            balanced = [s for s in companies.values() if all(s.get(y, 0) > 0 for y in span)]

            def total(group, year):
                return sum(s[year] for s in group if s.get(year, 0) > 0)

            reporting_start = [s for s in companies.values() if s.get(start, 0) > 0]
            reporting_end = [s for s in companies.values() if s.get(end, 0) > 0]
            individual = [_cagr(s[start], s[end], end - start) for s in balanced]
            rows.append({
                "desde": start, "hasta": end, "empresas_balanceado": len(balanced),
                "empresas_con_ventas_inicio": len(reporting_start),
                "empresas_con_ventas_fin": len(reporting_end),
                "tcac_agregada_balanceado": _cagr(total(balanced, start), total(balanced, end),
                                                  end - start),
                "tcac_agregada_no_balanceado": _cagr(total(reporting_start, start),
                                                     total(reporting_end, end), end - start),
                "tcac_mediana_por_empresa_balanceado": round(statistics.median(individual), 4)
                if len(individual) >= MIN_GROUP else None,
            })  # fmt: skip
            a, b = rows[-1]["tcac_agregada_no_balanceado"], rows[-1]["tcac_agregada_balanceado"]
            rows[-1]["efecto_composicion"] = round(a - b, 4) if None not in (a, b) else None
        result[cat] = rows
    return result


def high_growth(
    series: dict[int, dict[int, tuple]], categories: dict[int, str], excluded: set[tuple]
) -> dict:
    """Proporción de empresas de alto crecimiento (definición Eurostat–OCDE) por año final.

    `series`: expediente → año → (empleados, ventas). Las empresa-año con empleo atípico se
    excluyen de la medición por empleo."""
    span, threshold = HIGH_GROWTH["anios"], (1 + HIGH_GROWTH["tasa_anual"]) ** HIGH_GROWTH["anios"]
    counts: dict[tuple, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for company, years in series.items():
        cat = categories.get(company)
        for year, (employees, sales) in years.items():
            start = years.get(year - span)
            if not cat or start is None or (start[0] or 0) < HIGH_GROWTH["empleados_iniciales"]:
                continue
            c = counts[(cat, year)]
            if employees is not None and not {(company, year), (company, year - span)} & excluded:
                c[0] += 1
                c[1] += employees / start[0] > threshold
            if sales and start[1] and sales > 0 and start[1] > 0:
                c[2] += 1
                c[3] += sales / start[1] > threshold
    result: dict[str, list] = defaultdict(list)
    for (cat, year), (n_emp, hg_emp, n_sales, hg_sales) in sorted(counts.items()):
        result[cat].append({"anio": year, "elegibles_empleo": n_emp,
                            "alto_crecimiento_empleo": _share(hg_emp, n_emp),
                            "elegibles_ventas": n_sales,
                            "alto_crecimiento_ventas": _share(hg_sales, n_sales)})  # fmt: skip
    return dict(result)


def procurement_dependence(
    awards: dict[tuple, float], sales: dict[tuple, float], categories: dict[int, str]
) -> dict:
    """Monto adjudicado en SERCOP sobre ventas del mismo año, por categoría y año.

    Es una medida de exposición, no de dependencia probada: la adjudicación no es el ingreso
    reconocido en el año (los contratos pueden ejecutarse en varios años)."""
    groups: dict[tuple, dict] = defaultdict(lambda: {"con_ventas": 0, "ratios": []})
    for (company, year), value in sales.items():
        cat = categories.get(company)
        if not cat or value <= 0:
            continue
        group = groups[(cat, year)]
        group["con_ventas"] += 1
        if awards.get((company, year), 0) > 0:
            group["ratios"].append(awards[(company, year)] / value)
    result: dict[str, list] = defaultdict(list)
    for (cat, year), group in sorted(groups.items()):
        ratios = group["ratios"]
        result[cat].append({
            "anio": year, "empresas_con_ventas": group["con_ventas"],
            "empresas_adjudicadas": len(ratios),
            "proporcion_adjudicadas": _share(len(ratios), group["con_ventas"]),
            "adjudicado_sobre_ventas": quartiles(ratios),
            "adjudicadas_con_mitad_o_mas": sum(r >= 0.5 for r in ratios),
            "adjudicadas_por_encima_de_ventas": sum(r > 1 for r in ratios),
        })  # fmt: skip
    return dict(result)
