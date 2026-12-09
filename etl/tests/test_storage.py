"""Integridad, publicación y concurrencia del backend local, sin red."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from io import BytesIO

import pytest

from etl.contracts import PublicationBlocked
from etl.contracts.financial import load_contract
from etl.storage import LocalStore


def put(store, content=b"fixture", area="bronze", key="scvs/v1/fixture.txt", **kwargs):
    return store.put(
        area, key, BytesIO(content), sha256=hashlib.sha256(content).hexdigest(), **kwargs
    )


def test_integridad_idempotencia_y_reapertura(tmp_path):
    store = LocalStore(tmp_path)
    info = put(store)
    assert put(store) == info
    with LocalStore(tmp_path).open(info.area, info.key) as stream:
        assert stream.read() == b"fixture"
    assert info.size == 7
    assert len(list((tmp_path / "bronze").rglob("*.txt"))) == 1
    assert not list(tmp_path.rglob(".incoming-*"))


def test_no_sobrescribe_original_y_hash_fallido_no_deja_objeto(tmp_path):
    store = LocalStore(tmp_path)
    original = put(store)
    with pytest.raises(FileExistsError):
        put(store, b"otro contenido")
    assert store.stat(original.area, original.key) == original
    with pytest.raises(ValueError, match="SHA256"):
        store.put("silver", "erroneo", BytesIO(b"cuerpo"), sha256="0" * 64)
    assert not (tmp_path / "silver/erroneo").exists()
    assert not list(tmp_path.rglob(".incoming-*"))


def test_escritores_concurrentes_mismo_objeto(tmp_path):
    store = LocalStore(tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: put(store), range(12)))
    assert all(x == results[0] for x in results)
    assert len(list((tmp_path / "bronze").rglob("*.txt"))) == 1


@pytest.mark.parametrize("key", ["../privado", "/absoluto", "a//b", "a/./b", "a\\b", "a/../b"])
def test_claves_inseguras_no_se_escriben(tmp_path, key):
    with pytest.raises(ValueError):
        put(LocalStore(tmp_path), key=key)


def test_enlace_y_raiz_publica_rechazados(tmp_path):
    store = LocalStore(tmp_path)
    (tmp_path / "bronze/enlace").symlink_to(tmp_path / "documents", target_is_directory=True)
    with pytest.raises(ValueError):
        put(store, key="enlace/archivo")
    root = tmp_path / "publica"
    root.mkdir(mode=0o755)
    with pytest.raises(ValueError, match="0700"):
        LocalStore(root)


def test_exports_requiere_autorizacion_privado_no(tmp_path):
    store = LocalStore(tmp_path)
    contract = load_contract()
    put(store, area="documents")
    with pytest.raises(ValueError):
        put(store, area="exports")
    with pytest.raises(PublicationBlocked):
        put(store, area="exports", contract=contract)
    authorized = replace(
        contract, reuse_status="authorized", license_id="fixture", reuse_evidence="fixture"
    )
    assert put(store, area="exports", contract=authorized).area == "exports"


def test_error_de_lectura_no_publica_objeto_parcial(tmp_path):
    class Broken:
        def read(self, size):
            raise OSError("lectura fallida")

    store = LocalStore(tmp_path)
    with pytest.raises(OSError):
        store.put("bronze", "fallido", Broken(), sha256="0" * 64)
    assert not (tmp_path / "bronze/fallido").exists()
    assert not list(tmp_path.rglob(".incoming-*"))


def test_backup_restauracion_muestra_y_repeticion(tmp_path):
    from etl.storage.backup import backup, restore

    store = LocalStore(tmp_path / "origen")
    info = put(store)
    archive = tmp_path / "backup.zip"
    backup(store, [info], archive)
    destination = LocalStore(tmp_path / "restaurado")
    assert restore(destination, archive) == [info]
    assert restore(destination, archive) == [info]
    with pytest.raises(FileExistsError):
        backup(store, [info], archive)


def test_backup_alterado_no_es_restaurado(tmp_path):
    import json
    import zipfile
    from dataclasses import asdict

    from etl.storage.backup import restore

    info = put(LocalStore(tmp_path / "origen"))
    archive = tmp_path / "alterado.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("manifest.json", json.dumps([asdict(info)]))
        z.writestr("0", b"ALTERAR")
    destination = LocalStore(tmp_path / "restaurado")
    with pytest.raises(ValueError, match="SHA256"):
        restore(destination, archive)
    assert not list((tmp_path / "restaurado/bronze").rglob("*.txt"))


def test_escritores_concurrentes_distintos_no_reemplazan_ganador(tmp_path):
    store = LocalStore(tmp_path)

    def attempt(body):
        try:
            return put(store, body)
        except FileExistsError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, [b"primero", b"segundo"]))
    assert sum(x is not None for x in results) == 1
    with store.open("bronze", "scvs/v1/fixture.txt") as stream:
        assert stream.read() in {b"primero", b"segundo"}
    assert len(list((tmp_path / "bronze").rglob("*.txt"))) == 1


def test_restaurar_export_exige_permiso_actual(tmp_path):
    from etl.storage.backup import backup, restore

    authorized = replace(
        load_contract(), reuse_status="authorized", license_id="fixture", reuse_evidence="fixture"
    )
    source = LocalStore(tmp_path / "source")
    info = put(source, area="exports", contract=authorized)
    archive = tmp_path / "export.zip"
    backup(source, [info], archive)
    destination = LocalStore(tmp_path / "destination")
    with pytest.raises(ValueError, match="contrato"):
        restore(destination, archive)
    assert restore(destination, archive, contracts={(info.area, info.key): authorized}) == [info]
