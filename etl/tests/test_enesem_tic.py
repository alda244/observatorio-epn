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


def test_numbers_follow_each_edition_style_including_mixed_percentages():
    number = enesem_tic._number
    assert number("17.325,32", "es") == 17325.32
    assert number(" 1,710 ", "us") == 1710
    assert number("44.1%", "us") == 0.441
    assert abs(number("39,1%", "us") - 0.391) < 1e-12  # 2021: miles con coma, % con coma decimal
    assert number("964,665,905", "us") == 964665905


def test_harmonized_shares_use_concepts_not_codes_across_questionnaires():
    old = [
        {"f_exp": "2", "Año": "2019", "des_sector": "Comercio", "des_tamano": "Grande Empresa",
         "tic2_11": "1", "tic2_8": "1", "tic1_1": "1"},
        {"f_exp": "2", "Año": "2019", "des_sector": "Comercio", "des_tamano": "Grande Empresa",
         "tic2_11": "2", "tic2_8": "2", "tic1_1": ""},
    ]  # fmt: skip
    new = [{"f_exp": "1", "Año": "2022", "des_sector": "Comercio", "des_tamano": "Grande Empresa",
            "tic2_2a": "1", "tic2_6": "1", "tic2_8": "2", "tic1_1": "1"}]  # fmt: skip
    shares = {
        (r["anio"], r["concepto"], r["dimension"]): r
        for r in enesem_tic.harmonized_shares(old) + enesem_tic.harmonized_shares(new)
    }
    # «página web» es tic2_8 en el cuestionario antiguo y tic2_6 en el nuevo
    assert shares[(2019, "pagina_web", "total")]["valor"] == 0.5
    assert shares[(2022, "pagina_web", "total")]["valor"] == 1.0
    assert shares[(2022, "red_local", "total")]["valor"] == 0.0  # tic2_8 nuevo = LAN
    inversion = shares[(2019, "inversion_tic", "total")]
    assert inversion["valor"] == 0.5 and inversion["observaciones"] == 1  # en blanco no es «sí»
