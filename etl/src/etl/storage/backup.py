"""Respaldo portable de objetos por interfaz; transporte Drive externo al negocio."""

import hashlib
import json
import os
import tempfile
import zipfile
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path

from etl.contracts import Contract
from etl.storage.local import ObjectInfo, ObjectStore


def backup(store: ObjectStore, objects: list[ObjectInfo], target: Path) -> str:
    if len({(o.area, o.key) for o in objects}) != len(objects):
        raise ValueError("Objetos duplicados en respaldo")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=".backup-")
    os.close(descriptor)
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps([asdict(o) for o in objects]))
            for index, info in enumerate(objects):
                if store.stat(info.area, info.key) != info:
                    raise ValueError("Objeto cambió antes del respaldo")
                with (
                    store.open(info.area, info.key) as source,
                    archive.open(str(index), "w") as dest,
                ):
                    digest = hashlib.sha256()
                    size = 0
                    for block in iter(lambda: source.read(1024 * 1024), b""):
                        dest.write(block)
                        digest.update(block)
                        size += len(block)
                    if (digest.hexdigest(), size) != (info.sha256, info.size):
                        raise ValueError("Objeto cambió durante el respaldo")
        with open(temporary, "rb") as stream:
            os.fsync(stream.fileno())
            bundle_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
        os.link(temporary, target)  # Nombre nuevo, nunca reemplaza un respaldo.
        directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        os.unlink(temporary)
    return bundle_sha256


def restore(
    store: ObjectStore,
    source: Path,
    *,
    max_bytes: int = 100 * 1024 * 1024,
    expected_bundle_sha256: str | None = None,
    contracts: Mapping[tuple[str, str], Contract] | None = None,
) -> list[ObjectInfo]:
    """Restauración incremental idempotente, sin extracción de rutas ZIP.

    Exports sin contrato no se restauran: el backend exige nueva autorización.
    Un fallo posterior puede dejar objetos previos ya verificados, nunca parciales.
    """
    if expected_bundle_sha256 is not None:
        with source.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected_bundle_sha256:
                raise ValueError("Bundle de respaldo alterado")
    with zipfile.ZipFile(source) as archive:
        if archive.getinfo("manifest.json").file_size > 1024 * 1024:
            raise ValueError("Manifiesto excesivo")
        infos = [ObjectInfo(**row) for row in json.loads(archive.read("manifest.json"))]
        names = ["manifest.json", *(str(i) for i in range(len(infos)))]
        if sorted(archive.namelist()) != sorted(names):
            raise ValueError("Miembros de respaldo inesperados")
        if len({(o.area, o.key) for o in infos}) != len(infos):
            raise ValueError("Objetos duplicados")
        if any(type(o.size) is not int or o.size < 0 for o in infos):
            raise ValueError("Tamaño inválido")
        if sum(o.size for o in infos) > max_bytes:
            raise ValueError("Presupuesto de restauración excedido")
        for index, info in enumerate(infos):
            if archive.getinfo(str(index)).file_size != info.size:
                raise ValueError("Tamaño de objeto no coincide")
        results = []
        for index, info in enumerate(infos):
            with archive.open(str(index)) as stream:
                results.append(
                    store.put(
                        info.area,
                        info.key,
                        stream,
                        sha256=info.sha256,
                        contract=(contracts or {}).get((info.area, info.key)),
                    )
                )
        return results
