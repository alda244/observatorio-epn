from etl.procesamiento.remote_watch import check


def test_new_catalog_resources_and_annual_editions_are_detected_without_false_positives():
    sources = [
        {"fuente": "A", "modo": "x", "ckan": "a", "prefijo": "a/"},
        {"fuente": "B", "modo": "x", "ckan_anual": "ventas-{anio}"},
        {"fuente": "C", "modo": "x", "carpeta_anual": "https://inec/{anio}/"},
        {"fuente": "D", "modo": "x", "ckan": "caido"},
    ]
    catalog = {"result": {"metadata_modified": "2026-12-01T00", "resources": [
        {"id": "r1", "name": "viejo", "url": "https://x/descargar/archivo_2025.csv"},
        {"id": "r2", "name": "nuevo 2026", "url": "https://x/descargar/archivo_2026.csv"},
    ]}}  # fmt: skip

    def get_json(url):
        if url.endswith("caido"):
            raise OSError("sin red")
        return catalog if url.endswith("=a") else {"success": url.endswith("ventas-2027")}

    result = check(sources, set(), {"a/archivo_2025.csv"}, get_json,
                   lambda url: 200 if "2027" in url else 404, 2027)  # fmt: skip
    a, b, c, d = result
    assert a["recursos_no_registrados"] == ["nuevo 2026"] and a["registrado_en_bronce"]
    assert b["edicion_nueva"] is True and c["edicion_nueva"] is True
    assert d["error"] == "OSError" and d["edicion_nueva"] is None
