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
    sercop = next(d for d in DATASETS if d["id"] == "sercop-adjudicaciones-cohorte")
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


def test_multi_resource_record_keeps_license_per_year_and_excludes_2021(tmp_path):
    import json

    from etl.commands.sri_sales import CATALOG_LICENSES

    assert CATALOG_LICENSES[2021] is None and CATALOG_LICENSES[2022] == "cc-by"
    sri = next(d for d in DATASETS if d["id"] == "sri-ventas-compras-formulario-104")
    years = [y for y in (2020, 2021, 2022) if CATALOG_LICENSES.get(y)]

    def loader():
        return {
            "recursos": [{"archivo": f"sri_ventas_{y}.csv", "columnas": ["anio"], "filas": [[y]],
                          "filas_fuente": 1, "periodo": str(y), "licencia": "CC-BY"}
                         for y in years],
            "diccionario": [["anio", "Año"]],
        }  # fmt: skip

    summary = prepare({sri["id"]: loader}, tmp_path)
    entry = next(c for c in summary["conjuntos"] if c["identificador"] == sri["id"])
    assert entry["recursos"] == ["sri_ventas_2020.csv", "sri_ventas_2022.csv"]
    meta = json.loads((tmp_path / sri["id"] / "metadatos.json").read_text())
    assert [d["licencia"] for d in meta["distribuciones"]] == ["CC-BY", "CC-BY"]
    assert not (tmp_path / sri["id"] / "sri_ventas_2021.csv").exists()
