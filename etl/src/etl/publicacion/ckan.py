"""Previsualización privada del catálogo, sin llamadas de escritura ni exportaciones."""

import re


def preview_catalog(catalog):
    release = catalog["fingerprint"]
    if not re.fullmatch("[a-f0-9]{64}", release):
        raise ValueError("Versión de catálogo inválida")
    packages = {}
    for dataset in catalog["datos"]:
        key = dataset["dataset"]
        if not re.fullmatch("[a-z][a-z0-9_]*", key) or key in packages:
            raise ValueError("Dataset inválido o duplicado")
        packages[key] = {
            "name": "observatorio-" + key.replace("_", "-"),
            "title": key.replace("_", " ").capitalize(),
            "version": release,
            "private": True,
            "resources": [],
            "extras": [{"key": "filas", "value": str(dataset["rows"])}],
        }
    return [packages[key] for key in sorted(packages)]
