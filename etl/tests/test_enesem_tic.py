from etl.fuentes import enesem_tic

TWO_LEVELS = (
    ";;;;;;;\n;;;;;;;\n"
    ";Código sector económico;Descripción sector económico;Número de empresas;;;"
    "Valor invertido en TIC;Índice\n"
    ";;;Total;Con inversión en TIC;%;;\n"
    ";;Total Nacional;17.325,32;7.805,50;0,4505;1.290.347.874,48;\n"
    ";1;Manufactura;2.140,34;986,21;0,4608;104.029.058,05;\n"
    ";;;;;;;\n;Elaboración: INEC;;;;;;\n"
).encode()

THREE_LEVELS = (
    ";;;;;;;\n"
    ";Código sector económico;Descripción sector económico;Total de empresas;"
    "Empresas con acceso a internet según uso;;;\n"
    ";;;Total empresas; Enviar y recibir correos electrónicos;;Utilizar servicios en la nube;\n"
    ";;;;Total;%;Total;%\n"
    ";;Total Nacional;17.325,32;16.457,57;0,9499;12.336,68;0,7121\n"
    ";3;Comercio;8.634,78;8.537,78;0,9888;5.661,00;0,6556\n"
    ";;;;;;;\n"
).encode()


def test_two_level_table_keeps_counts_percentages_and_amounts():
    records = enesem_tic.parse_table(TWO_LEVELS, "1A", "Inversión en TIC")
    by = {(r["categoria"], r["indicador"]): r for r in records}
    assert by[("Total Nacional", "Con inversión en TIC (%)")]["valor"] == 0.4505
    assert by[("Manufactura", "Con inversión en TIC")]["valor"] == 986.21
    assert by[("Manufactura", "Valor invertido en TIC")]["unidad"] == "usd"
    assert all(r["dimension"] == "sector" for r in records)


def test_three_level_table_labels_each_option_and_its_percentage():
    records = enesem_tic.parse_table(THREE_LEVELS, "3A", "Uso de internet")
    labels = {(r["categoria"], r["indicador"]): r["valor"] for r in records}
    assert labels[("Comercio", "Utilizar servicios en la nube (%)")] == 0.6556
    assert labels[("Comercio", "Enviar y recibir correos electrónicos")] == 8537.78
    assert labels[("Total Nacional", "Total de empresas")] == 17325.32


def test_microdata_reproduction_weights_each_company_once():
    import pytest

    raw = b"id_empresa;cod_sector;f_exp;tic1_1\n1;3;2,5;1\n2;3;1,5;2\n3;1;4;1\n"
    totals = enesem_tic.reproduce_investment(raw)
    assert totals["3"] == {"empresas": 4.0, "con_inversion": 2.5}
    assert totals["Total Nacional"]["con_inversion"] == 6.5
    with pytest.raises(ValueError):
        enesem_tic.reproduce_investment(raw + b"1;3;1;1\n")
