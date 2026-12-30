from decimal import Decimal as D

from etl.procesamiento import financial_variants as v


def test_gross_margin_matches_the_official_operand_and_only_falls_back_with_a_reason():
    assert v.gross_margin_variant(D(100), D(60), D(60)) == (
        D("0.4"),
        "summary_sales_production_cost",
        "igual_al_oficial",
    )
    assert v.gross_margin_variant(D(100), None, D(70)) == (
        D("0.3"),
        "statement_costo_ventas_produccion",
        "resumen_ausente",
    )
    value, scope, reason = v.gross_margin_variant(D(100), D(0), D(80))
    assert (value, reason) == (D("0.2"), "resumen_cero_con_estado_positivo")
    assert v.gross_margin_variant(D(100), D(0), D(0))[2] == "igual_al_oficial"  # cero coherente
    assert v.gross_margin_variant(D(0), D(10), D(10))[0] is None
    assert v.gross_margin_variant(D(100), None, D(-5))[2] == "sin_costo_valido"


def test_derived_equity_grades_evidence_and_never_relies_only_on_the_identity():
    assert v.derived_equity(D(100), D(130), D(0), [D(-20)]) == (
        D(-30),
        "corroborado_por_patrimonio_negativo_en_anios_adyacentes",
    )
    assert v.derived_equity(D(100), D(130), D(0), [D(5)])[1] == "solo_igualdad_contable"
    assert v.derived_equity(D(100), D(130), D(30), []) == (D(-30), "patrimonio_publicado_sin_signo")
    assert v.derived_equity(D(0), D(130), D(0), [])[1] == "componentes_no_validos"
    assert v.derived_equity(D(100), D(60), D(40), [])[1] == "no_aplica"  # cuadra
    assert v.derived_equity(None, D(1), D(0), [])[1] == "componentes_incompletos"


def test_employment_outliers_separate_isolated_jumps_from_sustained_level_changes():
    history = {2012: D(8), 2013: D(8), 2014: D(9), 2015: D(7262), 2016: D(6), 2017: D(8)}
    assert v.employment_outlier(D(7262), history, 2015) == "salto_aislado"
    growth = {2012: D(10), 2013: D(11), 2014: D(12), 2015: D(13), 2016: D(900), 2017: D(950)}
    assert v.employment_outlier(D(900), growth, 2016) == "cambio_de_nivel"
    assert v.employment_outlier(D(12), {2012: D(10), 2013: D(11), 2014: D(12)}, 2014) is None
