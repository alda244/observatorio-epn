from etl.procesamiento import business_intelligence as bi


def test_category_and_size_follow_cohort_and_copci_rules():
    assert bi.category("J6201.01") == "TEC" and bi.category("J5820.01") == "TEC"
    assert bi.category("J5811.01") is None and bi.category("G4711") == "G"
    assert [bi.size_band(v) for v in (0, 100_000, 100_001, 5_000_001)] == [
        None, "micro", "pequena", "grande"]  # fmt: skip
    assert bi.quartiles([1.0] * 9) is None and bi.quartiles(list(range(11)))["mediana"] == 5


def test_permanence_ignores_years_without_observable_exits_and_measures_entrants():
    firms = {i: ("G", 10.0, 1.0) for i in range(20)}
    rankings = {
        2016: dict(firms),
        2017: dict(firms),  # sin salidas: años reconstruidos
        2018: {i: v for i, v in firms.items() if i < 15} | {100 + i: ("G", 5.0, -1.0)
                                                            for i in range(10)},
        2019: {i: v for i, v in firms.items() if i < 15} | {100 + i: ("G", 5.0, 1.0)
                                                            for i in range(5)},
    }  # fmt: skip
    result = bi.permanence(rankings, horizons=(1,), observable_from=2018)
    assert [e["anio"] for e in result["por_anio_inicial"]["G"]] == [2017, 2018]
    assert result["por_anio_inicial"]["G"][0]["presentes_t_mas_1"] == 0.75
    assert result["curva_desde_la_entrada"]["G"][0] == {"edad": 1, "entradas": 10,
                                                        "presentes": 0.5}  # fmt: skip
    assert [e["tasa_de_salida"] for e in result["salidas_anuales"]] == [0.0, 0.25, 0.2]


def test_balanced_panel_separates_composition_effect_and_high_growth_uses_three_years():
    sales = {"TEC": {i: dict.fromkeys(range(2020, 2024), 100.0) for i in range(10)}}
    sales["TEC"][99] = {2023: 1000.0}  # entrante: solo infla el agregado no balanceado
    growth = bi.balanced_growth(sales, [(2020, 2023)])["TEC"][0]
    assert growth["tcac_agregada_balanceado"] == 0.0 and growth["efecto_composicion"] == 0.2599
    series = {i: {2020: (10, 100.0), 2023: (14 if i < 3 else 11, 140.0)} for i in range(12)}
    result = bi.high_growth(series, dict.fromkeys(range(12), "C"), {(11, 2023)})["C"][0]
    assert result["elegibles_empleo"] == 11 and result["alto_crecimiento_empleo"] == 0.2727
    assert result["alto_crecimiento_ventas"] == 1.0  # 40 % en tres años supera 33,1 %


def test_procurement_exposure_counts_awardees_and_flags_awards_above_sales():
    sales = {(i, 2024): 100.0 for i in range(12)}
    awards = {(0, 2024): 150.0, (1, 2024): 60.0, (2, 2024): 10.0}
    row = bi.procurement_dependence(awards, sales, dict.fromkeys(range(12), "M"))["M"][0]
    assert row["empresas_adjudicadas"] == 3 and row["proporcion_adjudicadas"] == 0.25
    assert row["adjudicadas_con_mitad_o_mas"] == 2 and row["adjudicadas_por_encima_de_ventas"] == 1
    assert row["adjudicado_sobre_ventas"] is None  # menos de 10 adjudicadas: no se publica


def test_selection_gap_skips_years_where_most_results_are_unpublished():
    published = {i: ("C", 100.0 + i, -5.0 if i < 3 else 4.0) for i in range(12)}
    hidden = {i: ("C", 100.0, None if i < 7 else 1.0) for i in range(12)}
    gap = bi.selection_gap({2013: published, 2014: hidden}, cohort={0, 1, 2, 3})["C"]
    assert gap[0]["todas"]["proporcion_con_perdidas"] == 0.25
    assert gap[0]["cohorte"]["mediana_margen_resultado"] is None  # 4 < 10 sociedades
    assert gap[1]["todas"]["con_resultado_publicado"] == 5
    assert gap[1]["todas"]["mediana_margen_resultado"] is None  # 5 de 12: menos de la mitad
