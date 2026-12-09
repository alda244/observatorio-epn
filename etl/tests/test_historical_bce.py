"""Deteccion de forma (periodo en filas vs. en columnas) de las hojas BCE."""

from etl.pipeline.historical import bce


def test_hoja_con_periodo_en_filas_se_vuelve_larga():
    filas = [
        ["Trimestres", "Agricultura", "Pesca"],
        ["", "", ""],
        ["2012.I", 100.0, 50.0],
        ["2012.II", 110.0, 55.0],
    ]
    registros = bce.tidy_sheet(filas, "Of_Corr_brut_agr")
    assert {"serie": "Agricultura", "periodo": "2012.I", "valor": 100.0} in registros
    assert len(registros) == 4


def test_hoja_con_periodo_en_columnas_se_vuelve_larga_con_identificadores():
    filas = [
        ["SECCIÓN CIIU", "CIE", "Descripción", 2018.0, 2019.0],
        ["A -Agricultura", "01", "Cultivo de cereales", 633152.0, 675270.0],
        ["", "02", "Cultivo de arroz", 297541.0, 298986.0],
    ]
    registros = bce.tidy_sheet(filas, "Produccion")
    assert len(registros) == 4
    primera = next(r for r in registros if r["CIE"] == "01" and r["periodo"] == "2018")
    assert primera["valor"] == 633152.0
    # La seccion se hereda de la fila anterior (celda combinada en el xlsx).
    segunda = next(r for r in registros if r["CIE"] == "02" and r["periodo"] == "2018")
    assert segunda["SECCIÓN CIIU"] == "A -Agricultura"


def test_hoja_de_portada_o_sin_encabezado_reconocible_se_omite():
    assert bce.tidy_sheet([["Millones de USD"], [""]], "Portada") == []
    assert bce.tidy_sheet([["texto", "mas texto"], ["x", "y"]], "HojaRara") == []


def test_periodo_anual_como_float_no_se_confunde_con_decimal():
    filas = [["Año", "PIB"], [1965.0, 2339.03], [1966.0, 2442.57]]
    registros = bce.tidy_sheet(filas, "Retro PIB nominal")
    assert {r["periodo"] for r in registros} == {"1965", "1966"}
