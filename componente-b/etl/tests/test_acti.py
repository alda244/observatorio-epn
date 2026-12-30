from etl.fuentes.acti import _value, parse_tables

SAMPLE = """,,,,,
"TABLA 7. EMPRESAS QUE REALIZARON ACTIVIDADES
(EXPRESADO EN PORCENTAJE)",,,,ÍNDICE>>,,
Actividades de innovación,,,%,,
SOFTWARE,,,17.60%,,
HARDWARE,,,15.47%,,
"TABLA 7.1. SEGÚN SECTOR",,,,,
Sector económico,Software,Hardware,,,
TOTAL,17.60%,15.47%,,,
MANUFACTURA,3.39%,3.02%,,,
"Fuente: Encuesta Nacional de Innovación 2012-2014",,,,,
Elaborado: Instituto Nacional de Estadística y Censos,,,,,
"""


def test_tabulados_are_split_by_table_with_header_rows_and_proportions():
    tables = parse_tables(SAMPLE)
    assert [t["titulo"][:9] for t in tables] == ["TABLA 7. ", "TABLA 7.1"]
    assert tables[0]["encabezado"] == ["Actividades de innovación", "%"]
    assert tables[0]["filas"][0] == {"categoria": "SOFTWARE", "valores": [0.176]}
    assert tables[1]["filas"][1]["valores"] == [0.0339, 0.0302]
    assert tables[1]["notas"] == ["Fuente: Encuesta Nacional de Innovación 2012-2014"]
    assert _value("1,386.66") == 1386.66 and _value("167,309,813") == 167309813.0
    assert _value("n.d.") == "n.d."
