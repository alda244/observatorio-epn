"""Parseo de los cuadros REEM: punto de millar, coma decimal, notas al pie."""

from etl.pipeline.historical import reem_tabulados as rt


def test_parse_valor_separa_millar_decimal_y_porcentaje():
    assert rt._parse_valor("791.790") == (791790.0, False)
    assert rt._parse_valor("51,17%") == (51.17, True)
    assert rt._parse_valor("100,00%") == (100.0, True)
    assert rt._parse_valor("") == (None, False)
    assert rt._parse_valor("texto") == (None, False)


def _filas_cuadro():
    return [
        ["CUADRO N° 2", ""],
        ["TOTAL EMPRESAS (UNIVERSO REEM), PERÍODO 2012 - 2025\nPOR AÑO\n(Número)", ""],
        ["", "Índice"],
        ["Año", "Nro. Empresas"],
        ["2012", "791.790"],
        ["2013", "877.485"],
        ["*Nota al pie que ocupa solo la primera celda de la fila.", ""],
        ["Fuente: Registro Estadístico de Empresas - REEM 2025", ""],
    ]


def test_tidy_cuadro_ignora_notas_al_pie_y_vuelve_largo():
    registros, meta = rt.tidy_cuadro(_filas_cuadro(), "1.1.2")
    assert meta["omitido"] is None
    assert len(registros) == 2
    assert registros[0] == {
        "cuadro": "1.1.2",
        "categoria": "2012",
        "serie": "Nro. Empresas",
        "valor": 791790.0,
        "valor_crudo": "791.790",
        "es_porcentaje": False,
    }


def test_tidy_cuadro_con_estructura_irreconocible_se_omite_sin_fallar():
    registros, meta = rt.tidy_cuadro([["solo una fila"]], "9.9.9")
    assert registros == []
    assert meta["omitido"] == "estructura_no_reconocida"
