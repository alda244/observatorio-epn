"""Variantes analíticas de indicadores financieros, separadas de las fórmulas Gold aprobadas.

Ninguna función modifica valores originales ni indicadores oficiales: cada variante devuelve su
valor, la fórmula, el operando usado y el motivo de uso, para publicarse aparte y compararse."""

from __future__ import annotations

from decimal import Decimal

VARIANTS_VERSION = "variantes-v1"
GROSS_MARGIN_FORMULA = "(ventas - costo_ventas_produccion) / ventas"
DERIVED_EQUITY_FORMULA = "activo - pasivo"


def gross_margin_variant(
    sales: Decimal | None,
    cost_summary: Decimal | None,
    cost_statement: Decimal | None,
) -> tuple[Decimal | None, str | None, str]:
    """(valor, alcance del costo usado, motivo) del margen bruto alternativo.

    El oficial exige el costo del resumen. La variante usa el del estado financiero cuando el
    resumen falta o publica 0 mientras el estado financiero registra un costo positivo. Los
    operandos deben ser no negativos y las ventas positivas."""
    if sales is None or sales <= 0:
        return None, None, "ventas_no_positivas_o_ausentes"
    summary_zero_conflict = cost_summary == 0 and cost_statement is not None and cost_statement > 0
    if cost_summary is not None and cost_summary >= 0 and not summary_zero_conflict:
        return (sales - cost_summary) / sales, "summary_sales_production_cost", "igual_al_oficial"
    if cost_statement is None or cost_statement < 0:
        return None, None, "sin_costo_valido"
    reason = "resumen_cero_con_estado_positivo" if summary_zero_conflict else "resumen_ausente"
    return (sales - cost_statement) / sales, "statement_costo_ventas_produccion", reason


def derived_equity(
    assets: Decimal | None,
    liabilities: Decimal | None,
    equity: Decimal | None,
    adjacent_equity: list[Decimal],
) -> tuple[Decimal | None, str]:
    """(patrimonio derivado, evidencia) para balances que no cuadran por el patrimonio publicado.

    Se deriva cuando el patrimonio publicado es 0 (o positivo con la brecha exacta de un signo
    perdido), activo y pasivo existen y el balance no cuadra. La igualdad contable no basta
    como prueba: la evidencia se gradúa con los años adyacentes de la misma empresa."""
    if assets is None or liabilities is None or equity is None:
        return None, "componentes_incompletos"
    if abs(assets - liabilities - equity) <= 1:
        return None, "no_aplica"
    if equity > 0 and assets > 0 and abs(assets - liabilities + equity) <= 1:
        # La brecha es exactamente el doble del patrimonio: se publicó sin su signo negativo.
        return -equity, "patrimonio_publicado_sin_signo"
    if equity != 0:
        return None, "no_aplica"
    if assets <= 0 or liabilities < 0:
        return None, "componentes_no_validos"
    value = assets - liabilities
    if value >= 0:
        return value, "patrimonio_cero_con_activo_mayor_que_pasivo"
    if any(e < 0 for e in adjacent_equity):
        return value, "corroborado_por_patrimonio_negativo_en_anios_adyacentes"
    return value, "solo_igualdad_contable"


def employment_outlier(value: Decimal, history: dict[int, Decimal], year: int) -> str | None:
    """Clase de un conteo de empleados atípico frente a la mediana propia, o None.

    Distingue un salto aislado (los años adyacentes coinciden con la mediana) de un cambio de
    nivel sostenido, que puede ser real (crecimiento, fusión) y no se marca como error."""
    others = sorted(v for y, v in history.items() if y != year)
    if len(others) < 2:
        return None
    median = others[len(others) // 2]
    if median <= 0:
        return None
    if not (value > 20 * max(median, Decimal(1)) or value < median / 20):
        return None
    neighbours = [history[y] for y in (year - 1, year + 1) if y in history]
    if neighbours and all(
        not (n > 20 * max(median, Decimal(1)) or n < median / 20) for n in neighbours
    ):
        return "salto_aislado"
    return "cambio_de_nivel"
