"""Approved indicator formulas with explicit operand lineage and unavailable reasons."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from pathlib import Path

import polars as pl
import pyarrow as pa

from etl.pipeline.historical.consolidation import INDICATORS, annual_growth, parse_exact, ratio
from etl.pipeline.historical.gold_io import RATIO, RowsWriter, stored_decimal

INDICATOR = pa.schema(
    [
        ("expediente", pa.int64()),
        ("anio", pa.int64()),
        ("indicator", pa.string()),
        ("formula_version", pa.string()),
        ("unit", pa.string()),
        ("value", RATIO),
        ("value_exact", pa.string()),
        ("status", pa.string()),
        ("reason", pa.string()),
        ("operand_ids", pa.list_(pa.string())),
    ]
)


@dataclass(frozen=True)
class Operand:
    value: Decimal | None
    eligible: bool
    ids: tuple[str, ...]


class Unavailable(Exception):
    pass


def load_operands(path: Path) -> dict:
    result: dict = {}
    needed = [(c, "statement_total") for c in ("activo", "pasivo", "patrimonio")]
    needed += [
        (c, "statement_" + c) for c in ("activo_corriente", "pasivo_corriente", "inventarios")
    ]
    needed += [
        ("ventas", "sales_revenue"),
        ("empleados", "reported_persons_not_FTE"),
        ("utilidad_neta", "summary_net_result"),
        ("costo_ventas_produccion", "summary_sales_production_cost"),
        ("gastos_financieros", "bi_reported_gastos_financieros"),
        ("gasto_personal", "verified_personnel_total"),
        ("impuesto_renta", "summary_reported_income_tax"),
        ("utilidad_antes_impuestos", "summary_reported_pretax"),
    ]
    lookup = pl.DataFrame({"concept": [k[0] for k in needed], "scope": [k[1] for k in needed]})
    frame = (
        pl.scan_parquet(path)
        .join(lookup.lazy(), on=["concept", "scope"], how="semi")
        .select(
            [
                "expediente",
                "concept",
                "scope",
                "value_exact",
                "ratio_eligible",
                "selected_measure_id",
                "candidate_ids",
            ]
        )
        .collect(engine="streaming")
    )
    for row in frame.iter_rows(named=True):
        ids = (
            (row["selected_measure_id"],)
            if row["selected_measure_id"]
            else tuple(row["candidate_ids"])
        )
        result.setdefault(row["expediente"], {})[(row["concept"], row["scope"])] = Operand(
            parse_exact(row["value_exact"]), row["ratio_eligible"], ids
        )
    return result


def calculate(
    name: str, current: dict, previous: dict, year: int, previous_year: int | None
) -> dict:
    used: list[str] = []

    def get(concept: str, scope: str, lag: bool = False) -> Decimal:
        if lag and previous_year != year - 1:
            raise Unavailable("nonconsecutive_or_missing_previous_year")
        operand = (previous if lag else current).get((concept, scope))
        if operand is None:
            raise Unavailable("missing_operand:" + concept)
        used.extend(operand.ids)
        if operand.value is None:
            raise Unavailable("missing_or_ambiguous_operand:" + concept)
        if not operand.eligible:
            raise Unavailable("quality_blocked_operand:" + concept)
        return operand.value

    def stock(concept: str, lag: bool = False) -> Decimal:
        return get(
            concept,
            "statement_total"
            if concept in ("activo", "pasivo", "patrimonio")
            else "statement_" + concept,
            lag,
        )

    def sales(lag: bool = False):
        return get("ventas", "sales_revenue", lag)

    def profit(lag: bool = False):
        return get("utilidad_neta", "summary_net_result", lag)

    def employees(lag: bool = False):
        return get("empleados", "reported_persons_not_FTE", lag)

    def divide(numerator, denominator):
        value = ratio(numerator, denominator)
        if value is None:
            raise Unavailable("nonpositive_or_invalid_denominator")
        return value

    def average(concept):
        now, before = stock(concept), stock(concept, True)
        if now <= 0 or before <= 0:
            raise Unavailable("nonpositive_average_stock_operand")
        return (now + before) / 2

    value, reason = None, None
    unit = (
        "USD_nominal"
        if name in ("variacion_utilidad", "capital_trabajo")
        else "USD_nominal_per_reported_person"
        if name in ("ventas_por_empleado", "remuneracion_media")
        else "coefficient"
    )
    try:
        with localcontext() as ctx:
            ctx.prec = 80
            if name.startswith("crecimiento_"):
                func = {
                    "crecimiento_ventas": sales,
                    "crecimiento_activos": lambda lag=False: stock("activo", lag),
                    "crecimiento_empleo": employees,
                }[name]
                now, before = func(), func(True)
                value = annual_growth(now, before, year, previous_year)
                if value is None:
                    raise Unavailable("nonpositive_growth_base")
            elif name == "variacion_utilidad":
                value = profit() - profit(True)
            elif name == "margen_neto":
                value = divide(profit(), sales())
            elif name == "margen_bruto":
                revenue = sales()
                value = divide(
                    revenue - get("costo_ventas_produccion", "summary_sales_production_cost"),
                    revenue,
                )
            elif name == "roa_promedio":
                # La definición aprobada requiere saldos de dos ejercicios consecutivos.
                value = divide(profit(), average("activo"))
            elif name == "roe_promedio":
                value = divide(profit(), average("patrimonio"))
            elif name == "liquidez_corriente":
                value = divide(stock("activo_corriente"), stock("pasivo_corriente"))
            elif name == "prueba_acida":
                ac, inv = stock("activo_corriente"), stock("inventarios")
                if inv < 0 or inv > ac:
                    raise Unavailable("inventory_outside_current_assets")
                value = divide(ac - inv, stock("pasivo_corriente"))
            elif name == "capital_trabajo":
                value = stock("activo_corriente") - stock("pasivo_corriente")
            elif name == "endeudamiento_activos":
                value = divide(stock("pasivo"), stock("activo"))
            elif name == "endeudamiento_patrimonio":
                value = divide(stock("pasivo"), stock("patrimonio"))
            elif name == "autonomia_patrimonial":
                value = divide(stock("patrimonio"), stock("activo"))
            elif name == "peso_pasivo_corriente":
                value = divide(stock("pasivo_corriente"), stock("pasivo"))
            elif name == "rotacion_activos_promedio":
                value = divide(sales(), average("activo"))
            elif name == "ventas_por_empleado":
                value = divide(sales(), employees())
            elif name == "remuneracion_media":
                value = divide(get("gasto_personal", "verified_personnel_total"), employees())
            elif name == "intensidad_gasto_financiero":
                value = divide(get("gastos_financieros", "bi_reported_gastos_financieros"), sales())
            elif name == "tasa_impositiva_efectiva":
                value = divide(
                    get("impuesto_renta", "summary_reported_income_tax"),
                    get("utilidad_antes_impuestos", "summary_reported_pretax"),
                )
            else:
                raise ValueError("Indicador no implementado: " + name)
    except Unavailable as error:
        reason = str(error)
    stored = stored_decimal(value, 12, rounded=True)
    if value is not None and stored is None:
        reason = "outside_decimal38_12_storage"
    return {
        "indicator": name,
        "unit": unit,
        "value": stored,
        "value_exact": str(value) if value is not None else None,
        "status": "calculated" if stored is not None else "unavailable",
        "reason": reason,
        "operand_ids": sorted(set(used)),
    }


def materialize_indicators(
    path: Path,
    target: Path,
    observed: pl.DataFrame,
    previous: dict,
    previous_year: int | None,
    year: int,
    provenance: dict,
) -> dict:
    current = load_operands(path)
    with RowsWriter(target, INDICATOR, provenance) as writer:
        for exp in observed["expediente"].to_list():
            for name in INDICATORS:
                if name == "concentracion_hhi_cohorte":
                    continue
                row = calculate(
                    name, current.get(exp, {}), previous.get(exp, {}), year, previous_year
                )
                writer.append(
                    {
                        "expediente": exp,
                        "anio": year,
                        "formula_version": provenance["rule_version"],
                        **row,
                    }
                )
    return current
