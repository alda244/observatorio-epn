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
