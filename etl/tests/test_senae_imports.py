import hashlib

from etl.fuentes.senae_imports import aggregate, ict_category

HEADER = "FEC_INGRESO|SUBPARTIDA|PAIS_ORIGEN|PESO_NETO|FOB|CIF"


def test_aggregate_detects_delimiter_and_classifies_ict_goods():
    rows = ["2025-01-03|8471300000|CN-CHINA|2.5|1000.5|1100", "2025-01-09|6110309000|KH|1|10|12",
            "2025-02-01|8517130000|US-EEUU|0.3|500|520", "mal|formada"]  # fmt: skip
    piped = aggregate([HEADER + "\n", *[r + "\n" for r in rows]], lambda: "x")
    assert piped["filas_validas"] == 3 and piped["filas_invalidas"] == 1
    assert piped["por_mes"]["2025-01"]["fob"] == 1010.5
    categories = {r["categoria"] for r in piped["tic_por_mes"]}
    assert categories == {"computadoras_y_perifericos", "equipos_de_comunicacion"}
    comma = aggregate([HEADER.replace("|", ",") + "\n", rows[0].replace("|", ",") + "\n"],
                      lambda: hashlib.sha256(b"").hexdigest())  # fmt: skip
    assert comma["filas_validas"] == 1 and ict_category("6110309000") is None


def test_only_authorized_consumption_lines_feed_the_comparable_series():
    header = "ESTADO_DECLARACION|REGIMEN|FEC_INGRESO|SUBPARTIDA|PAIS_ORIGEN|PESO_NETO|FOB|CIF\n"
    rows = ["10-SALIDA AUTORIZADA|10-IMPORTACION A CONSUMO|2025-01-03|8471300000|CN|1|100|110\n",
            "10-SALIDA AUTORIZADA|20-IMPORTACION TEMPORAL|2025-01-04|8471300000|CN|1|900|910\n",
            "20-ANULADA|10-IMPORTACION A CONSUMO|2025-01-05|8471300000|CN|1|500|510\n"]  # fmt: skip
    result = aggregate([header, *rows], lambda: "x")
    assert result["filas_validas"] == 3 and result["filas_comparables"] == 1
    assert result["por_mes"]["2025-01"]["fob"] == 100
    assert sum(r["fob"] for r in result["por_regimen_y_estado"]) == 1500
    courier = aggregate([header, rows[1].replace("20-IMPORTACION TEMPORAL", "91-COURIER")],
                        lambda: "x", simplified=True)  # fmt: skip
    assert courier["filas_comparables"] == 1
