import json

from etl.publicacion.open_data import (
    DATASETS,
    OPERATIONS,
    dcat_catalog,
    prepare,
    to_csv,
    validate,
    verify_publication,
)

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


def _two_products(tmp_path):
    def loader():
        return ["anio", "valor"], [[2024, 0.5]], {"filas_fuente": 1}

    serie = "inec-enesem-tic-serie-2016-2024"
    return prepare({INEC["id"]: loader, serie: loader}, tmp_path)


def test_every_product_has_an_operation_and_counts_follow_each_criterion(tmp_path):
    assert {d["id"] for d in DATASETS} == set(OPERATIONS)
    count = _two_products(tmp_path)["conteo"]
    # Dos productos de la misma operación (ENESEM) y una sola institución.
    assert (count["productos"], count["operaciones"], count["instituciones"]) == (2, 1, 1)
    assert count["recursos"] == 2 and count["minimo_requerido"] == 6


def test_publication_counts_only_external_https_with_matching_hashes(tmp_path):
    _two_products(tmp_path)
    files = {}
    for dataset in (INEC["id"], "inec-enesem-tic-serie-2016-2024"):
        files[f"/{dataset}/datos.csv"] = (tmp_path / dataset / "datos.csv").read_bytes()

    def get(url):
        path = "/" + url.split("/abiertos/", 1)[1]
        if path in files:
            return 200, files[path]
        derived = tmp_path / path.lstrip("/")  # Parquet y JSON derivados del mismo CSV
        return (200, derived.read_bytes()) if derived.suffix in (".parquet", ".json") and (
            derived.is_file()) else (404, b"")  # fmt: skip

    local = verify_publication(tmp_path, "http://127.0.0.1:8001/abiertos", get)
    assert local["conjuntos_verificados"] == 2 and local["publicados_verificables"] == 0
    remote = verify_publication(tmp_path, "https://datos.epn.edu.ec/abiertos", get)
    assert remote["publicados_verificables"] == 2 and remote["cumple_minimo_de_seis"] is False
    files[f"/{INEC['id']}/datos.csv"] = b"alterado"
    tampered = verify_publication(tmp_path, "https://datos.epn.edu.ec/abiertos", get)
    assert tampered["conjuntos_verificados"] == 1
    assert tampered["conjuntos"][0]["fallos"] == [{"archivo": "datos.csv",
                                                   "problema": "SHA-256 distinto"}]  # fmt: skip


def test_dcat_catalog_uses_absolute_download_urls_and_checksums(tmp_path):
    _two_products(tmp_path)
    catalog = dcat_catalog(tmp_path, "https://datos.epn.edu.ec/abiertos/")
    first = catalog["dcat:dataset"][0]["dcat:distribution"][0]
    assert first["dcat:downloadURL"] == f"https://datos.epn.edu.ec/abiertos/{INEC['id']}/datos.csv"
    assert len(first["spdx:checksum"]["spdx:checksumValue"]) == 64
    assert first["dct:license"].startswith("https://creativecommons.org/")


def test_open_dataset_maps_to_a_valid_private_ckan_package_and_keeps_history(tmp_path):
    from etl.publicacion.ckan import validate_package
    from etl.publicacion.open_data import ckan_package

    summary = _two_products(tmp_path)
    assert summary["historial"][-1]["altas"] == sorted(
        [INEC["id"], "inec-enesem-tic-serie-2016-2024"]
    )
    meta = json.loads((tmp_path / INEC["id"] / "metadatos.json").read_text())
    package = ckan_package(meta, "https://datos.epn.edu.ec/abiertos")
    assert validate_package(package) == [] and package["private"] is True
    again = _two_products(tmp_path)  # sin cambios: no se añade otra versión
    assert len(again["historial"]) == 1
