from etl.procesamiento.coverage import coverage

YEARS = range(2012, 2016)


def test_definitions_separate_rows_sales_zeros_and_positive_sales():
    rows = [
        # 1: ventas positivas en los cuatro años
        *[(1, y, True, "reported", 10.0) for y in YEARS],
        # 2: estados financieros todos los años, ventas solo desde 2014 (como las 415 reales)
        (2, 2012, True, None, None),
        (2, 2013, True, None, None),
        (2, 2014, True, "reported", 5.0),
        (2, 2015, True, "reported", 6.0),
        # 3: ventas reportadas en cero en 2013: cuenta como ventas, no como positivas
        (3, 2012, True, "reported", 1.0),
        (3, 2013, True, "reported", 0.0),
        (3, 2014, True, "reported", 2.0),
        (3, 2015, True, "reported", 3.0),
        # 4: hueco intermedio en 2013 (sin fila ese año) y discrepancia en 2015
        (4, 2012, True, "reported", 1.0),
        (4, 2014, True, "reported", 1.0),
        (4, 2015, True, "source_discrepancy", None),
        (9, 2011, True, "reported", 1.0),  # fuera del panel: se ignora
    ]
    result = coverage(rows, YEARS)
    assert result["historia_completa"] == {"fila": 3, "ventas": 2, "ventas_positivas": 1}
    assert result["empresas_por_anio"]["ventas"][2012] == 3
    assert result["empresas_por_anio"]["fila"][2012] == 4
    assert result["ventas_cero_por_anio"][2013] == 1
    assert result["ventas_no_reportadas_por_anio"][2015] == 1
    comparison = result["comparacion_historia_completa_fila_vs_ventas_primer_anio"]
    assert comparison["solo_historia_completa_fila"] == 1  # la empresa 2
    assert comparison["solo_ventas_2012"] == 1  # la empresa 4, sin fila en 2013
    assert result["huecos_intermedios_ventas"] == {
        "anios_ausentes": 1,
        "empresas": 1,
        "por_anio": {2013: 1},
    }


def test_empty_input_yields_zero_counts_without_inventing_years():
    result = coverage([], YEARS)
    assert result["historia_completa"] == {"fila": 0, "ventas": 0, "ventas_positivas": 0}
    assert result["huecos_intermedios_ventas"]["anios_ausentes"] == 0
