"""Catálogo de datos abiertos preparado por `etl historico preparar-datos-abiertos`.

Solo sirve conjuntos elegibles y preparados, y solo los archivos que nombran sus metadatos
(recursos, diccionario y metadatos): ninguna ruta se construye con texto del cliente."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from api.config import open_data_dir


@lru_cache(maxsize=4)
def _read(path: str, stamp: int) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _json(path: Path) -> dict | None:
    return _read(str(path), path.stat().st_mtime_ns) if path.is_file() else None


def catalog() -> dict | None:
    root = open_data_dir()
    summary = _json(root / "catalogo.json")
    if summary is None:
        return None
    datasets = []
    for entry in summary["conjuntos"]:
        meta = (
            _json(root / entry["identificador"] / "metadatos.json") if entry["preparado"] else None
        )
        datasets.append(entry | ({"metadatos": meta} if meta else {}))
    return {k: v for k, v in summary.items() if k != "conjuntos"} | {"conjuntos": datasets}


def resource(dataset: str, name: str) -> Path | None:
    """Ruta de un archivo autorizado del conjunto, o None."""
    root = open_data_dir()
    summary = _json(root / "catalogo.json")
    entry = next((c for c in (summary or {}).get("conjuntos", []) if c["identificador"] == dataset),
                 None)  # fmt: skip
    if not entry or not (entry["elegible"] and entry["preparado"]):
        return None
    meta = _json(root / dataset / "metadatos.json") or {}
    names = {"metadatos.json"}
    names |= {d["archivo"] for d in meta.get("distribuciones", [])}
    if meta.get("distribucion"):
        names.add(meta["distribucion"]["archivo"])
    if meta.get("diccionario"):
        names.add(meta["diccionario"])
    if name not in names:
        return None
    path = root / dataset / name
    return path if path.is_file() else None
