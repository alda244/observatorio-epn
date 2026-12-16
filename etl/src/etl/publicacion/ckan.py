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


def prepare_catalog():
    """Validate pinned, authenticated resources before staging private CKAN packages."""
    import json
    import os
    from urllib.request import Request, urlopen

    from dotenv import dotenv_values

    from etl import config

    settings = {**dotenv_values(config.RAIZ / ".env"), **os.environ}
    token = settings["API_PRIVATE_TOKEN"]
    base = "http://127.0.0.1:" + str(int(settings.get("API_PUERTO", "8001"))) + "/v1/privado/gold"

    def read(url):
        with urlopen(
            Request(url, headers={"Authorization": "Bearer " + token}), timeout=30
        ) as response:
            return json.load(response)

    catalog = read(base + "/datasets")
    packages = preview_catalog(catalog)
    for package, item in zip(
        packages, sorted(catalog["datos"], key=lambda r: r["dataset"]), strict=True
    ):
        key = item["dataset"]
        version = package["version"]
        url = f"{base}/{version}/datasets/{key}/datos"
        sample = read(url + "?limit=1")
        if (
            sample["fingerprint"] != version
            or sample["dataset"] != key
            or sample["total"] != item["rows"]
            or len(sample["datos"]) != min(1, item["rows"])
        ):
            raise ValueError(f"Recurso inconsistente: {key}")
        origin = (
            "INEC"
            if key.startswith("reem_")
            else "BCE"
            if key == "bce_serie"
            else "SCVS, INEC, BCE"
            if key == "referencias_fuentes"
            else "SCVS"
        )
        package.update(
            author="Observatorio EPN",
            notes=f"Fuente ecuatoriana: {origin}. "
            "Acceso privado mediante FastAPI con token Bearer y cursor. Redistribución pendiente.",
            resources=[dict(name=key, url=url, format="JSON", url_type="api")],
        )
        package["extras"].extend(
            [
                dict(key="procedencia", value=origin),
                dict(key="claves", value=json.dumps(item["key_columns"])),
                dict(key="licencia", value="pendiente_de_verificacion"),
                dict(
                    key="referencias", value=f"{base}/{version}/datasets/referencias_fuentes/datos"
                ),
            ]
        )
    target = config.DATOS / "seleccion/ckan" / (catalog["fingerprint"] + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(packages, indent=2, ensure_ascii=False))
    temp.replace(target)
    print(json.dumps(dict(paquetes=len(packages), destino=str(target))))
