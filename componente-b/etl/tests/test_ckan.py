import pytest

from etl.publicacion.ckan import preview_catalog


def test_catalog_is_private_and_has_no_links_or_internal_keys():
    item = {"dataset": "empresa_anio", "rows": 2, "release_key": 12}
    catalog = {"fingerprint": "f" * 64, "datos": [item]}
    (package,) = preview_catalog(catalog)
    assert package["private"] and package["resources"] == []
    assert package["name"] == "observatorio-empresa-anio"
    assert "release_key" not in str(package)
    catalog["datos"].append(item)
    with pytest.raises(ValueError, match="duplicado"):
        preview_catalog(catalog)


def test_private_package_checks_release_and_omits_secrets(monkeypatch, tmp_path):
    import io
    import json
    import urllib.request

    from etl import config
    from etl.publicacion.ckan import prepare_catalog

    monkeypatch.setattr(config, "DATOS", tmp_path)
    monkeypatch.setenv("API_PRIVATE_TOKEN", "test-private-token")
    fingerprint = "a" * 64
    data = {"dataset": "empresa", "rows": 1, "key_columns": ["expediente"]}
    sample = {
        "fingerprint": fingerprint,
        "dataset": "empresa",
        "total": 1,
        "datos": [{"nombre": "dato privado"}],
    }

    def get(request, timeout):
        assert request.get_header("Authorization") == "Bearer test-private-token"
        response = (
            {"fingerprint": fingerprint, "datos": [data]}
            if request.full_url.endswith("/datasets")
            else sample
        )
        return io.BytesIO(json.dumps(response).encode())

    monkeypatch.setattr(urllib.request, "urlopen", get)
    prepare_catalog()
    output = (tmp_path / "seleccion/ckan" / (fingerprint + ".json")).read_text()
    assert "test-private-token" not in output and "dato privado" not in output
    assert json.loads(output)[0]["resources"][0]["url"].endswith(
        f"{fingerprint}/datasets/empresa/datos"
    )
    sample["fingerprint"] = "b" * 64
    with pytest.raises(ValueError, match="inconsistente"):
        prepare_catalog()


def test_licenses_take_the_most_restrictive_source_and_cite_their_evidence():
    from etl.publicacion.ckan import license_for

    inec = license_for("INEC")
    assert inec["licencia"] == "CC-BY-4.0" and inec["publicable"]
    mixed = license_for("SCVS, INEC, BCE")
    assert not mixed["publicable"]
    assert set(mixed["fuentes"]) == {"SCVS", "INEC", "BCE"}
    assert all(url.startswith("https://") for url in mixed["evidencia"])
    assert not license_for("SCVS")["publicable"] and not license_for("BCE")["publicable"]


def test_catalog_sync_is_idempotent_keeps_history_and_respects_licenses():
    from etl.publicacion.ckan import sync_packages

    store, calls = {}, []

    def action(name, data):
        calls.append(name)
        if name == "package_show":
            return store.get(data["id"])
        if name == "package_create":
            store[data["name"]] = dict(data)
        if name == "package_patch":
            store[data["id"]].update(data)
        return store.get(data.get("id") or data.get("name"))

    def package(version, publicable):
        return {
            "name": "observatorio-reem-estadistica",
            "extras": [{"key": "publicable", "value": publicable}],
            "resources": [{"url": f"https://x/{version}/reem", "name": "reem"}],
        }

    assert sync_packages([package("v1", "true")], action)["creados"] == 1
    assert store["observatorio-reem-estadistica"]["private"] is False
    assert sync_packages([package("v1", "true")], action)["sin_cambios"] == 1
    assert sync_packages([package("v2", "true")], action)["actualizados"] == 1
    urls = [r["url"] for r in store["observatorio-reem-estadistica"]["resources"]]
    assert urls == ["https://x/v1/reem", "https://x/v2/reem"]  # la versión anterior se conserva
    sync_packages([package("v2", "false")], action)
    assert store["observatorio-reem-estadistica"]["private"] is True


def _valid_package(**changes):
    import json

    version = "a" * 64
    package = {
        "name": "observatorio-reem-estadistica",
        "title": "Reem estadistica",
        "notes": "Fuente: INEC. Acceso privado mediante FastAPI con token Bearer y cursor.",
        "author": "Observatorio EPN",
        "version": version,
        "license_id": "cc-by",
        "private": True,
        "resources": [
            {
                "name": "reem_estadistica",
                "url": f"http://127.0.0.1:8001/v1/privado/gold/{version}/datasets/reem/datos",
                "format": "JSON",
            }
        ],
        "extras": [
            {"key": "filas", "value": "10"},
            {"key": "procedencia", "value": "INEC"},
            {"key": "claves", "value": "[]"},
            {"key": "licencia", "value": "CC-BY-4.0"},
            {"key": "publicable", "value": "true"},
            {"key": "atribucion", "value": "INEC"},
            {"key": "evidencia_licencia", "value": json.dumps(["https://www.inec.gob.ec"])},
        ],
    }
    return package | changes


def test_metadata_contract_accepts_valid_and_reports_each_problem():
    from etl.publicacion.ckan import ckan_license_id, validate_package

    assert validate_package(_valid_package()) == []
    assert "nombre_ckan_invalido" in validate_package(_valid_package(name="Observatorio X"))
    assert "license_id_no_coincide" in validate_package(_valid_package(license_id="notspecified"))
    assert "recurso_sin_version_fijada" in validate_package(
        _valid_package(resources=[{"name": "r", "url": "https://x/latest", "format": "JSON"}])
    )
    leaked = _valid_package(notes="Use Bearer " + "f" * 40)
    assert "posible_credencial" in validate_package(leaked)
    assert ckan_license_id("CC-BY-4.0+derechos_reservados+no_declarada") == "other-closed"
    assert ckan_license_id("no_declarada") == "notspecified"


def test_open_license_with_private_api_resource_stays_private():
    from etl.publicacion.ckan import is_public, sync_packages, validate_package

    package = _valid_package()
    assert not is_public(package)
    assert "publico_con_recurso_privado_o_licencia_cerrada" in validate_package(
        package | {"private": False}
    )
    created = []
    sync_packages(
        [package], lambda name, data: created.append(data) if name != "package_show" else None
    )
    assert created[0]["private"] is True
    public_url = "https://datos.example/v1/empresas/reem/" + "a" * 64
    open_package = package | {"resources": [{"name": "r", "url": public_url, "format": "CSV"}]}
    assert is_public(open_package)


def test_catalogo_selecciona_la_version_solicitada(monkeypatch, tmp_path):
    import json

    import typer

    from etl import config
    from etl.commands.open_data import _catalogo

    monkeypatch.setattr(config, "DATOS", tmp_path)
    carpeta = tmp_path / "seleccion/ckan"
    carpeta.mkdir(parents=True)
    for huella in ("f" * 64, "a" * 64):
        (carpeta / f"{huella}.json").write_text(json.dumps([{"version": huella}]))
    with pytest.raises(typer.BadParameter, match="varias versiones"):
        _catalogo(None)
    assert _catalogo("a" * 64)[1] == [{"version": "a" * 64}]
    with pytest.raises(typer.BadParameter, match="inválida"):
        _catalogo("../test")
    (carpeta / ("a" * 64 + ".json")).write_text(json.dumps([{"version": "b" * 64}]))
    with pytest.raises(typer.BadParameter, match="no coincide"):
        _catalogo("a" * 64)
