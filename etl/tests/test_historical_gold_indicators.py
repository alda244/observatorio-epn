from decimal import Decimal

import pytest

from etl.pipeline.historical.consolidation import INDICATORS
from etl.pipeline.historical.gold_indicators import Operand, calculate
from etl.pipeline.historical.gold_io import stored_decimal


def operands():
    def op(value, name):
        return Operand(Decimal(value), True, (name,))

    current = {}
    previous = {}
    for name, value, before in [
        ("activo", "100", "80"),
        ("pasivo", "40", "30"),
        ("patrimonio", "60", "40"),
        ("activo_corriente", "50", "40"),
        ("pasivo_corriente", "25", "20"),
        ("inventarios", "10", "8"),
    ]:
        scope = (
            "statement_total" if name in ("activo", "pasivo", "patrimonio") else "statement_" + name
        )
        current[(name, scope)] = op(value, name)
        previous[(name, scope)] = op(before, name + ":prior")
    for concept, scope, value, before in [
        ("ventas", "sales_revenue", "100", "80"),
        ("empleados", "reported_persons_not_FTE", "10", "8"),
        ("utilidad_neta", "summary_net_result", "20", "10"),
        ("costo_ventas_produccion", "summary_sales_production_cost", "60", "50"),
        ("gastos_financieros", "bi_reported_gastos_financieros", "5", "4"),
        ("gasto_personal", "verified_personnel_total", "50", "40"),
        ("impuesto_renta", "summary_reported_income_tax", "2", "1"),
        ("utilidad_antes_impuestos", "summary_reported_pretax", "20", "10"),
    ]:
        current[(concept, scope)] = op(value, concept)
        previous[(concept, scope)] = op(before, concept + ":prior")
    return current, previous


@pytest.mark.parametrize("name", [n for n in INDICATORS if n != "concentracion_hhi_cohorte"])
def test_all_twenty_enterprise_formulas_have_operands_and_values(name):
    current, previous = operands()
    row = calculate(name, current, previous, 2025, 2024)
    assert row["status"] == "calculated" and row["value"].is_finite()
    assert row["operand_ids"] and row["reason"] is None
    expected = {
        "crecimiento_ventas": ".25",
        "crecimiento_activos": ".25",
        "crecimiento_empleo": ".25",
        "variacion_utilidad": "10",
        "margen_neto": ".2",
        "margen_bruto": ".4",
        "roe_promedio": ".4",
        "liquidez_corriente": "2",
        "prueba_acida": "1.6",
        "capital_trabajo": "25",
        "endeudamiento_activos": ".4",
        "autonomia_patrimonial": ".6",
        "peso_pasivo_corriente": ".625",
        "ventas_por_empleado": "10",
        "remuneracion_media": "5",
        "intensidad_gasto_financiero": ".05",
        "tasa_impositiva_efectiva": ".1",
    }
    if name in expected:
        assert row["value"] == Decimal(expected[name])


def test_negative_equity_retains_autonomy_but_blocks_roe_and_debt_equity():
    current, previous = operands()
    current[("patrimonio", "statement_total")] = Operand(Decimal(-10), True, ("equity-negative",))
    assert calculate("autonomia_patrimonial", current, previous, 2025, 2024)["value"] == Decimal(
        "-.1"
    )
    assert calculate("roe_promedio", current, previous, 2025, 2024)["status"] == "unavailable"
    assert (
        calculate("endeudamiento_patrimonio", current, previous, 2025, 2024)["status"]
        == "unavailable"
    )


def test_gaps_zero_denominators_and_alerts_do_not_become_values():
    current, previous = operands()
    assert calculate("crecimiento_ventas", current, previous, 2025, 2023)["status"] == "unavailable"
    current[("empleados", "reported_persons_not_FTE")] = Operand(Decimal(0), True, ("zero",))
    assert (
        calculate("ventas_por_empleado", current, previous, 2025, 2024)["status"] == "unavailable"
    )
    current[("activo", "statement_total")] = Operand(Decimal(100), False, ("bad-balance",))
    row = calculate("endeudamiento_activos", current, previous, 2025, 2024)
    assert row["value"] is None and "bad-balance" in row["operand_ids"]


def test_storage_preserves_exactness_or_reports_unavailable():
    assert stored_decimal(Decimal("0.0000001")) is None
    assert stored_decimal(Decimal("0.0000001"), 12) == Decimal("0.0000001")
    assert stored_decimal(Decimal("1e40")) is None
