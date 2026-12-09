"""Backend local privado: publicación atómica sin reemplazar objetos existentes."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol

from etl.contracts import Contract

AREAS = frozenset({"bronze", "silver", "quarantine", "exports", "documents", "artifacts"})


@dataclass(frozen=True)
class ObjectInfo:
    area: str
    key: str
    size: int
    sha256: str


class ObjectStore(Protocol):
    def put(
        self,
        area: str,
        key: str,
        source: BinaryIO,
        *,
        sha256: str,
        contract: Contract | None = None,
    ) -> ObjectInfo: ...

    def iter_objects(self, prefix: str) -> list[ObjectInfo]: ...

    def open(self, area: str, key: str) -> BinaryIO: ...

    def stat(self, area: str, key: str) -> ObjectInfo: ...


class LocalStore:
    """Raíz controlada por el usuario del servicio, sin acceso de otros usuarios.

    Un adaptador S3 deberá conservar create-if-absent, integridad e idempotencia.
    No expone rutas del proveedor como parte del contrato de negocio.
    """

    def __init__(self, root: Path, *, create: bool = True):
        if root.is_symlink():
            raise ValueError("La raíz no puede ser enlace")
        if create:
            root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.root = root.resolve()
        if self.root.stat().st_mode & 0o077:
            raise ValueError("La raíz requiere permisos privados 0700")
        for area in AREAS:
            path = self.root / area
            if path.is_symlink():
                raise ValueError("Área enlazada no permitida")
            if create:
                path.mkdir(exist_ok=True, mode=0o700)

    def _path(self, area: str, key: str) -> Path:
        if area not in AREAS or not isinstance(key, str) or not key:
            raise ValueError("Área o clave inválida")
        parts = key.split("/")
        if any(p in {"", ".", ".."} or not re.fullmatch(r"[A-Za-z0-9_.-]+", p) for p in parts):
            raise ValueError("Clave no portable o insegura")
        path = self.root / area
        for part in parts:
            path = path / part
            if path.is_symlink():
                raise ValueError("Enlace no permitido")
        if not path.resolve().is_relative_to(self.root / area):
            raise ValueError("Objeto fuera del área")
        return path

    def open(self, area: str, key: str) -> BinaryIO:
        path = self._path(area, key)
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        return os.fdopen(descriptor, "rb")

    def stat(self, area: str, key: str) -> ObjectInfo:
        with self.open(area, key) as stream:
            size = os.fstat(stream.fileno()).st_size
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return ObjectInfo(area, key, size, digest)

    def put(self, area, key, source, *, sha256, contract=None) -> ObjectInfo:
        path = self._path(area, key)
        if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
            raise ValueError("SHA256 requerido")
        if area == "exports":
            if contract is None:
                raise ValueError("Exports requiere contrato de reutilización")
            contract.require_publication()
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._path(area, key)
        descriptor, temporary = tempfile.mkstemp(prefix=".incoming-", dir=path.parent)
        try:
            digest = hashlib.sha256()
            with os.fdopen(descriptor, "wb") as destination:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    destination.write(block)
                    digest.update(block)
                destination.flush()
                os.fsync(destination.fileno())
            if digest.hexdigest() != sha256:
                raise ValueError("SHA256 no coincide; objeto rechazado")
            try:
                os.link(temporary, path)  # Publicación atómica; nunca reemplaza el destino.
            except FileExistsError:
                if self.stat(area, key).sha256 != sha256:
                    raise FileExistsError(
                        f"Objeto inmutable con contenido diferente: {area}/{key}"
                    ) from None
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            os.unlink(temporary)
        return self.stat(area, key)

    def iter_objects(self, prefix: str) -> list[ObjectInfo]:
        """Inventario acotado por prefijo; no sigue enlaces ni elimina temporales."""
        clean = prefix.rstrip("/")
        result = []
        for area in AREAS:
            base = self._path(area, clean)
            if not base.exists():
                continue
            for directory, dirs, files in os.walk(base, followlinks=False):
                if any((Path(directory) / d).is_symlink() for d in dirs):
                    raise ValueError("Enlace en inventario")
                for name in files:
                    path = Path(directory) / name
                    key = str(path.relative_to(self.root / area))
                    result.append(self.stat(area, key))
        return result
