"""Almacenamiento de objetos inmutables; negocio independiente de disco/S3."""

from etl.storage.local import LocalStore, ObjectInfo, ObjectStore

__all__ = ["LocalStore", "ObjectInfo", "ObjectStore"]
