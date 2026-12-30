"""Contrato de edición/recurso v1; no descarga ni publica datos."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

VERSION = "1.0.0"
SOURCE_IDS = frozenset(
    {"scvs", "reem", "enesem", "bce", "sri", "sercop", "arcotel", "sb", "seps", "corporate"}
)


class PublicationBlocked(ValueError):
    """No existe autorización documentada para redistribuir esta edición."""


def _text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Se requiere texto no vacío")
    return value


def _url(value: object) -> str:
    value = _text(value)
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("La procedencia requiere URL HTTPS sin credenciales")
    return value


@dataclass(frozen=True)
class Contract:
    """Metadata cerrada y serializable, aplicable a cualquier fuente ecuatoriana.

    Los identificadores source/dataset/edition no son rutas ni watermarks. El
    contrato no demuestra por sí mismo oficialidad, permiso ni acceso al origen.
    """

    contract_version: str
    source_id: str
    institution: str
    country: str
    dataset_id: str
    edition_id: str
    period_start: str
    period_end: str
    granularity: str
    population: str
    primary_key: tuple[str, ...]
    fields: tuple[tuple[str, str], ...]
    nullable_fields: tuple[str, ...]
    unit: str
    currency: str | None
    resource_format: str
    encoding: str | None
    delimiter: str | None
    decimal_separator: str | None
    publication_restrictions: tuple[str, ...]
    resource_path: str
    resource_url: str
    sha256: str
    captured_on: str
    cutoff_on: str | None
    provenance_ref: str
    quality_rules: tuple[str, ...]
    license_id: str | None
    license_url: str | None
    reuse_status: str
    reuse_evidence: str | None
    ciiu_revision: str

    @classmethod
    def from_dict(cls, data: dict) -> Contract:
        expected = set(cls.__dataclass_fields__)
        if set(data) != expected:
            raise ValueError(f"Campos faltantes/extra: {sorted(expected ^ set(data))}")
        if not isinstance(data["fields"], dict) or not data["fields"]:
            raise ValueError("fields debe declarar nombres y tipos")
        for field in ("primary_key", "quality_rules", "publication_restrictions"):
            if not isinstance(data[field], list) or not data[field]:
                raise ValueError(f"{field} debe ser una lista no vacía")
        if not isinstance(data["nullable_fields"], list):
            raise ValueError("nullable_fields debe ser lista")
        result = cls(
            **{
                **data,
                "fields": tuple(data["fields"].items()),
                "nullable_fields": tuple(data["nullable_fields"]),
                "primary_key": tuple(data["primary_key"]),
                "quality_rules": tuple(data["quality_rules"]),
                "publication_restrictions": tuple(data["publication_restrictions"]),
            }
        )
        result.validate()
        return result

    def to_dict(self) -> dict:
        data = asdict(self)
        data["fields"] = dict(self.fields)
        for name in ("primary_key", "quality_rules", "publication_restrictions", "nullable_fields"):
            data[name] = list(data[name])
        return data

    @classmethod
    def read(cls, path: Path) -> Contract:
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def validate(self) -> None:
        for name in (
            "institution",
            "dataset_id",
            "edition_id",
            "granularity",
            "population",
            "unit",
            "provenance_ref",
            "ciiu_revision",
        ):
            _text(getattr(self, name))
        if self.contract_version != VERSION or self.source_id not in SOURCE_IDS:
            raise ValueError("Versión o fuente no soportada")
        if self.country != "EC":
            raise ValueError("Solo fuentes ecuatorianas")
        start, end, captured = (
            date.fromisoformat(_text(getattr(self, name)))
            for name in ("period_start", "period_end", "captured_on")
        )
        if start > end:
            raise ValueError("Periodo invertido")
        if self.cutoff_on is not None and date.fromisoformat(_text(self.cutoff_on)) > captured:
            raise ValueError("Corte posterior a captura")
        if self.resource_format not in {
            "tsv",
            "csv",
            "json",
            "parquet",
            "xlsx",
            "pdf",
            "html",
            "zip",
        }:
            raise ValueError("Formato no soportado por v1")
        if self.encoding is not None:
            _text(self.encoding)
        for separator in (self.delimiter, self.decimal_separator):
            if separator is not None and (not isinstance(separator, str) or len(separator) != 1):
                raise ValueError("Separador físico inválido")
        for restriction in self.publication_restrictions:
            _text(restriction)
        if self.currency is not None and self.currency != "USD":
            raise ValueError("Moneda no soportada por v1; requiere nueva definición")
        names = dict(self.fields)
        if not set(self.nullable_fields) <= names.keys() or set(self.primary_key) & set(
            self.nullable_fields
        ):
            raise ValueError("Nulabilidad fuera de campos o sobre clave primaria")
        types = {"string", "integer", "number", "boolean", "date"}
        if any(not isinstance(k, str) or not k or v not in types for k, v in self.fields):
            raise ValueError("Nombre/tipo de campo inválido")
        if (
            len(set(self.primary_key)) != len(self.primary_key)
            or not set(self.primary_key) <= names.keys()
        ):
            raise ValueError("Clave duplicada o fuera de fields")
        for rule in self.quality_rules:
            _text(rule)
        _url(self.resource_url)
        path = PurePosixPath(_text(self.resource_path))
        if path.is_absolute() or ".." in path.parts or "\\" in self.resource_path:
            raise ValueError("Ruta de recurso insegura")
        if not isinstance(self.sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise ValueError("SHA256 inválido")
        if self.license_id is not None:
            _text(self.license_id)
        if self.license_url is not None:
            _url(self.license_url)
        if self.reuse_status not in {"pending", "restricted", "authorized"}:
            raise ValueError("Estado de reutilización inválido")
        if self.reuse_evidence is not None:
            _text(self.reuse_evidence)
        if self.reuse_status == "authorized" and (not self.reuse_evidence or not self.license_id):
            raise ValueError("Autorización sin evidencia")

    def require_publication(self) -> None:
        self.validate()
        if self.reuse_status != "authorized":
            raise PublicationBlocked("Reutilización pendiente/restringida: no publicar")

    def verify_resource(self, root: Path) -> None:
        """Comprueba ruta/hash dentro de una raíz local; no resuelve URLs."""
        self.validate()
        path = root / self.resource_path
        if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
            raise ValueError("Recurso fuera de raíz o enlace simbólico")
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != self.sha256:
            raise ValueError("Hash de recurso no coincide")
