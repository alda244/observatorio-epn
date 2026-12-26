"""Analítica complementaria de la cohorte: evolución por empresa, rankings y evolución sectorial.

Reutiliza las medidas e indicadores del Gold activo (sin recalcular sus fórmulas) y los agregados y
el HHI que el Gold ya publica por categoría. Las métricas nuevas (variación interanual, CAGR,
percentil en el sector, CR4) se documentan en `DICCIONARIO_DATOS.md`. Todo describe la cohorte del
Observatorio, no el mercado nacional."""

from __future__ import annotations

import bisect
from functools import lru_cache

from sqlalchemy import text

from api.db import read_only_connection

ACTIVE = "(SELECT release_key FROM public.v_gold_release WHERE active)"
SECTORS = ("TEC", "G", "C", "M", "K")
CONCEPTS = {
    "ventas": ("ventas", "sales_revenue"),
    "activo": ("activo", "statement_total"),
    "pasivo": ("pasivo", "statement_total"),
    "patrimonio": ("patrimonio", "statement_total"),
    "utilidad_neta": ("utilidad_neta", "summary_net_result"),
    "empleados": ("empleados", "reported_persons_not_FTE"),
}
RATIOS = {
    "margen_neto",
    "roa_promedio",
    "roe_promedio",
    "liquidez_corriente",
    "endeudamiento_activos",
    "autonomia_patrimonial",
    "rotacion_activos_promedio",
}


def _cagr(first: float, last: float, years: int) -> float | None:
    """Crecimiento anual compuesto; solo con valores positivos y al menos un año de distancia."""
    if years < 1 or first <= 0 or last <= 0:
        return None
    return (last / first) ** (1 / years) - 1


@lru_cache(maxsize=2)
def _sales_distribution(release: int) -> dict[tuple[str, int], tuple[float, ...]]:
    """Ventas reportadas ordenadas por categoría y año de una versión Gold (una sola lectura)."""
    with read_only_connection(timeout="60s") as connection:
        rows = connection.execute(
            text("""
                SELECT g.categoria_referencia, m.anio, m.value_exact::float
                FROM public.v_gold_medida_conciliada m
                JOIN public.v_gold_empresa g ON g.release_key=m.release_key
                  AND g.expediente=m.expediente
                WHERE m.release_key=:release AND m.concept='ventas' AND m.scope='sales_revenue'
                  AND m.status='reported'"""),
            {"release": release},
        ).all()
    grouped: dict[tuple[str, int], list[float]] = {}
    for sector, year, value in rows:
        grouped.setdefault((sector, year), []).append(value)
    return {key: tuple(sorted(values)) for key, values in grouped.items()}


def company_evolution(company_id: int) -> dict | None:
    with read_only_connection(timeout="20s") as connection:
        sector = connection.execute(
            text(
                f"""SELECT categoria_referencia FROM public.v_gold_empresa
                WHERE release_key={ACTIVE} AND expediente=:e"""
            ),
            {"e": company_id},
        ).scalar()
        if sector is None:
            return None
        rows = connection.execute(
            text(f"""
                SELECT anio, concept, scope, value_exact::numeric
                FROM public.v_gold_medida_conciliada
                WHERE release_key={ACTIVE} AND expediente=:e AND status='reported'
                ORDER BY anio"""),
            {"e": company_id},
        ).all()
        release = connection.execute(text(ACTIVE)).scalar()
    distribution = _sales_distribution(release)
    series: dict[int, dict] = {}
    for year, concept, scope, value in rows:
        name = next((k for k, v in CONCEPTS.items() if v == (concept, scope)), None)
        if name is None:
            continue
        point = series.setdefault(year, {"anio": year})
        point[name] = float(value)
        values = distribution.get((sector, year), ()) if name == "ventas" else ()
        if values:
            below = bisect.bisect_left(values, float(value))
            point["percentil_ventas_sector"] = round(100 * below / len(values), 1)
            point["empresas_sector"] = len(values)
    years = sorted(series)
    for previous, year in zip(years, years[1:], strict=False):
        for name in CONCEPTS:
            before, now = series[previous].get(name), series[year].get(name)
            if year - previous == 1 and before and now is not None and before > 0:
                series[year][f"variacion_{name}"] = now / before - 1
    growth = {}
    for name in CONCEPTS:
        valid = [(y, series[y][name]) for y in years if series[y].get(name) is not None]
        if len(valid) >= 2:
            (first_year, first), (last_year, last) = valid[0], valid[-1]
            growth[name] = {
                "desde": first_year,
                "hasta": last_year,
                "cagr": _cagr(first, last, last_year - first_year),
            }
    return {
        "expediente": company_id,
        "sector": sector,
        "serie": [series[y] for y in years],
        "crecimiento_compuesto": growth,
        "nota": (
            "Variación interanual solo entre años consecutivos con valor positivo; CAGR solo con "
            "valores inicial y final positivos. El percentil compara las ventas con las empresas "
            "de la misma categoría de la cohorte en ese año, no con el mercado nacional."
        ),
    }


def ranking(
    indicator: str,
    year: int,
    sector: str | None,
    province: str | None,
    limit: int,
    offset: int,
) -> dict:
    """Empresas ordenadas por una medida o un indicador del Gold activo en un año."""
    params = {
        "anio": year,
        "sector": sector,
        "provincia": province,
        "limit": limit,
        "offset": offset,
    }
    if indicator in CONCEPTS:
        concept, scope = CONCEPTS[indicator]
        source = f"""SELECT expediente, value_exact::numeric AS valor
            FROM public.v_gold_medida_conciliada
            WHERE release_key={ACTIVE} AND anio=:anio AND concept=:concept
              AND scope=:scope AND status='reported'"""
        params |= {"concept": concept, "scope": scope}
    elif indicator in RATIOS:
        source = f"""SELECT expediente, value_exact::numeric AS valor
            FROM public.v_gold_indicador
            WHERE release_key={ACTIVE} AND anio=:anio AND indicator=:indicator
              AND status='calculated'"""
        params |= {"indicator": indicator}
    else:
        raise ValueError("Indicador no admitido")
    query = f"""
        WITH s AS ({source}),
        f AS (
            SELECT s.expediente, s.valor, e.nombre, e.ruc, e.provincia, g.categoria_referencia
            FROM s
            JOIN public.v_gold_empresa g ON g.release_key={ACTIVE} AND g.expediente=s.expediente
            JOIN public.v_empresa_referencia e ON e.expediente=s.expediente
            WHERE (CAST(:sector AS text) IS NULL OR g.categoria_referencia=:sector)
              AND (CAST(:provincia AS text) IS NULL OR e.provincia=:provincia))
        SELECT expediente, nombre, ruc, provincia, categoria_referencia AS sector,
               valor::float AS valor, rank() OVER (ORDER BY valor DESC) AS posicion,
               count(*) OVER () AS total, sum(valor) OVER () AS suma_grupo
        FROM f ORDER BY valor DESC, expediente LIMIT :limit OFFSET :offset
    """
    with read_only_connection(timeout="20s") as connection:
        rows = [dict(r) for r in connection.execute(text(query), params).mappings()]
    total = rows[0]["total"] if rows else 0
    additive = indicator in CONCEPTS and indicator != "empleados"
    for row in rows:
        share = row.pop("suma_grupo")
        row.pop("total")
        row["participacion"] = (
            float(row["valor"] / float(share)) if additive and share and float(share) > 0 else None
        )
    return {
        "indicador": indicator,
        "anio": year,
        "total": total,
        "datos": rows,
        "nota": (
            "Participación sobre la suma de la población filtrada de la cohorte (solo medidas "
            "aditivas). No representa cuota del mercado nacional."
        ),
    }


@lru_cache(maxsize=32)
def _sector_evolution(release: int, sector: str) -> tuple:
    with read_only_connection(timeout="60s") as connection:
        params = {"release": release, "sector": sector}
        totals = (
            connection.execute(
                text("""
                SELECT anio, reported_values AS empresas_con_ventas,
                       sum_reported_exact::float AS ventas_totales,
                       coverage_cohort AS cobertura
                FROM public.v_gold_agregado_cohorte
                WHERE release_key=:release AND categoria_referencia=:sector
                  AND concept='ventas' AND scope='sales_revenue' AND panel='disponible'
                ORDER BY anio"""),
                params,
            )
            .mappings()
            .all()
        )
        hhi = dict(
            connection.execute(
                text("""SELECT anio, value FROM public.v_gold_indicador_categoria
                    WHERE release_key=:release AND categoria_referencia=:sector
                      AND indicator='concentracion_hhi_cohorte' AND panel='disponible'"""),
                params,
            ).all()
        )
        cr4 = dict(
            connection.execute(
                text("""
                    WITH s AS (
                        SELECT m.anio, m.value_exact::numeric AS v,
                               row_number() OVER (PARTITION BY m.anio
                                                  ORDER BY m.value_exact::numeric DESC) AS n
                        FROM public.v_gold_medida_conciliada m
                        JOIN public.v_gold_empresa g ON g.release_key=m.release_key
                          AND g.expediente=m.expediente
                        WHERE m.release_key=:release AND m.concept='ventas'
                          AND m.scope='sales_revenue' AND m.status='reported'
                          AND m.value_exact::numeric > 0 AND g.categoria_referencia=:sector)
                    SELECT anio, (sum(v) FILTER (WHERE n <= 4) / sum(v))::float
                    FROM s GROUP BY anio"""),
                params,
            ).all()
        )
        medians = {
            (r[0], r[1]): r[2]
            for r in connection.execute(
                text("""
                    SELECT i.anio, i.indicator,
                           percentile_cont(0.5) WITHIN GROUP (ORDER BY i.value_exact::numeric)
                    FROM public.v_gold_indicador i
                    JOIN public.v_gold_empresa g ON g.release_key=i.release_key
                      AND g.expediente=i.expediente
                    WHERE i.release_key=:release AND i.status='calculated'
                      AND i.indicator IN ('margen_neto', 'roa_promedio', 'liquidez_corriente',
                                          'endeudamiento_activos')
                      AND g.categoria_referencia=:sector
                    GROUP BY 1, 2"""),
                params,
            ).all()
        }
        procurement = {
            r[0]: (r[1], r[2], r[3])
            for r in connection.execute(
                text("""
                    SELECT coalesce(
                        extract(year FROM nullif(r.datos->>'fecha_adjudicacion','')::date)::int,
                        (r.datos->>'anio_paquete')::int),
                           count(*), count(DISTINCT r.expediente),
                           sum((r.datos->>'monto_usd')::numeric)::float
                    FROM public.registro_empresa_fuente r
                    JOIN public.v_gold_empresa g ON g.release_key=:release
                      AND g.expediente=r.expediente
                    WHERE r.fuente='sercop' AND g.categoria_referencia=:sector
                    GROUP BY 1"""),
                params,
            ).all()
            if r[0]
        }
    result = []
    for row in totals:
        year = row["anio"]
        adjudications = procurement.get(year)
        result.append(
            dict(row)
            | {
                "hhi": float(hhi[year]) if year in hhi and hhi[year] is not None else None,
                "cr4": cr4.get(year),
                "mediana_margen_neto": _float(medians.get((year, "margen_neto"))),
                "mediana_roa": _float(medians.get((year, "roa_promedio"))),
                "mediana_liquidez": _float(medians.get((year, "liquidez_corriente"))),
                "mediana_endeudamiento": _float(medians.get((year, "endeudamiento_activos"))),
                "adjudicaciones": adjudications[0] if adjudications else 0,
                "empresas_adjudicadas": adjudications[1] if adjudications else 0,
                "monto_adjudicado_usd": adjudications[2] if adjudications else None,
            }
        )
    return tuple(result)


def _float(value):
    return None if value is None else float(value)


def sector_evolution(sector: str) -> dict:
    with read_only_connection(timeout="5s") as connection:
        release = connection.execute(text(ACTIVE)).scalar()
    return {
        "sector": sector,
        "serie": list(_sector_evolution(release, sector)),
        "nota": (
            "Cohorte del Observatorio, no mercado nacional. HHI: el publicado por el Gold (panel "
            "disponible). CR4: participación de las cuatro mayores ventas del año en la categoría. "
            "Medianas de indicadores oficiales calculables. Contratación: adjudicaciones SERCOP de "
            "empresas de la categoría por año de adjudicación o, si falta (compras por catálogo "
            "electrónico sin fecha), por año del paquete OCDS."
        ),
    }


def warm_caches() -> None:
    """Llena las cachés por versión Gold activa: evolución de cada sector y ventas por sector."""
    with read_only_connection(timeout="5s") as connection:
        release = connection.execute(text(ACTIVE)).scalar()
    _sales_distribution(release)
    for sector in SECTORS:
        _sector_evolution(release, sector)
