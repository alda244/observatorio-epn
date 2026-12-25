import json

from etl.publicacion.open_data import DATASETS, prepare, to_csv, validate

INEC = next(d for d in DATASETS if d["id"] == "inec-enesem-tic-cuadros-2024")


def test_validation_rejects_closed_columns_mismatch_and_conditional_products():
    columns, rows = ["anio", "valor"], [[2024, 0.5]]
    text = to_csv(columns, rows)
    assert validate(INEC | {"filas_fuente": 1}, columns, rows, text) == []
    assert "conteo_distinto_de_la_fuente" in validate(
        INEC | {"filas_fuente": 2}, columns, rows, text
    )
    leaked = ["expediente", "valor"]
    assert "columnas_de_fuente_cerrada" in validate(INEC, leaked, rows, to_csv(leaked, rows))
    assert "licencia_no_abierta" in validate(
        INEC | {"licencia": "no_declarada"}, columns, rows, text
    )
    assert "csv_no_coincide_con_la_fuente" in validate(INEC, columns, rows + [[2025, 1]], text)
    sercop = next(d for d in DATASETS if d["id"].startswith("sercop"))
    assert "condicionado" in validate(sercop, columns, rows, text)


def test_prepare_writes_only_eligible_products_and_never_marks_them_published(tmp_path):
    def loader():
        return ["anio", "valor"], [[2024, 0.5], [2023, 0.4]], {"filas_fuente": 2}

    summary = prepare({INEC["id"]: loader, "sercop-adjudicaciones-cohorte": loader}, tmp_path)
    by_id = {c["identificador"]: c for c in summary["conjuntos"]}
    assert by_id[INEC["id"]]["preparado"] and by_id[INEC["id"]]["publicado"] is False
    assert not by_id["sercop-adjudicaciones-cohorte"]["preparado"]  # condicionado: no se escribe
    assert not (tmp_path / "sercop-adjudicaciones-cohorte").exists()
    meta = json.loads((tmp_path / INEC["id"] / "metadatos.json").read_text())
    assert meta["licencia_url"].startswith("https://creativecommons.org/")
    assert meta["distribucion"]["url_descarga"] is None and meta["distribucion"]["filas"] == 2
    assert summary["publicados"] == 0
