"""Previsualización privada del catálogo, sin llamadas de escritura ni exportaciones."""

import re

# Condiciones de reutilización comprobadas el 25-12-2026 en las fuentes oficiales.
# `publicable` indica si el recurso puede ofrecerse en abierto con atribución.
LICENSES = {
    "SCVS": {
        "licencia": "no_declarada",
        "publicable": False,
        "atribucion": "Superintendencia de Compañías, Valores y Seguros (SCVS)",
        "evidencia": [
            "https://appscvsmovil.supercias.gob.ec/ranking/",
            "https://www.datosabiertos.gob.ec/dataset/directorio-de-companias",
        ],
        "nota": "El portal y su paquete en el catálogo nacional no declaran licencia.",
    },
    "INEC": {
        "licencia": "CC-BY-4.0",
        "publicable": True,
        "atribucion": "Instituto Nacional de Estadística y Censos (INEC)",
        "evidencia": ["https://www.ecuadorencifras.gob.ec/directoriodeempresas/"],
        "nota": "La página del directorio declara Creative Commons Atribución 4.0.",
    },
    "BCE": {
        "licencia": "derechos_reservados",
        "publicable": False,
        "atribucion": "Banco Central del Ecuador (BCE)",
        "evidencia": ["https://www.bce.fin.ec/informacioneconomica"],
        "nota": "El sitio declara todos los derechos reservados; en el catálogo nacional sus "
        "paquetes combinan CC BY y CC BY-NC. Uso académico con cita.",
    },
    "SERCOP": {
        "licencia": "CC-BY",
        "publicable": True,
        "atribucion": "Servicio Nacional de Contratación Pública (SERCOP)",
        "evidencia": ["https://www.datosabiertos.gob.ec/dataset/contrataciones-abiertas-ecuador"],
        "nota": "OCDS bajo Creative Commons Atribución.",
    },
    "SRI": {
        "licencia": "CC-BY",
        "publicable": True,
        "atribucion": "Servicio de Rentas Internas (SRI)",
        "evidencia": ["https://www.datosabiertos.gob.ec/dataset/inscripciones-catastro-2023"],
        "nota": "Catastro de RUC bajo Creative Commons Atribución (versión no especificada).",
    },
}


def license_for(origin: str) -> dict:
    """Condición de reutilización de un producto: la más restrictiva de sus fuentes."""
    sources = [s.strip() for s in origin.split(",")]
    conditions = [LICENSES[s] for s in sources]
    if all(c["publicable"] for c in conditions) and len({c["licencia"] for c in conditions}) == 1:
        return {**conditions[0], "fuentes": sources}
    closed = [c for c in conditions if not c["publicable"]] or conditions
    return {
        "licencia": "+".join(sorted({c["licencia"] for c in conditions})),
        "publicable": all(c["publicable"] for c in conditions),
        "atribucion": "; ".join(c["atribucion"] for c in conditions),
        "evidencia": [u for c in conditions for u in c["evidencia"]],
        "nota": " ".join(c["nota"] for c in closed),
        "fuentes": sources,
    }


# Identificadores de licencia del registro de CKAN; con varias fuentes manda la más restrictiva.
CKAN_LICENSE_IDS = {
    "CC-BY-4.0": "cc-by",
    "CC-BY": "cc-by",
    "CC-BY-3.0-EC": "cc-by",
    "CC0-1.0": "cc-zero",
    "no_declarada": "notspecified",
    "derechos_reservados": "other-closed",
}
REQUIRED_EXTRAS = (
    "filas",
    "procedencia",
    "claves",
    "licencia",
    "publicable",
    "atribucion",
    "evidencia_licencia",
)
PRIVATE_PATH = "/v1/privado/"


def ckan_license_id(license_key: str) -> str:
    parts = license_key.split("+")
    for restrictive in ("derechos_reservados", "no_declarada"):
        if restrictive in parts:
            return CKAN_LICENSE_IDS[restrictive]
    return CKAN_LICENSE_IDS[parts[0]]


def is_public(package: dict) -> bool:
    """Público solo si la licencia lo permite y ningún recurso apunta al canal privado del API."""
    extras = {e["key"]: e["value"] for e in package.get("extras", [])}
    resources = package.get("resources", [])
    return (
        extras.get("publicable") == "true"
        and bool(resources)
        and not any(PRIVATE_PATH in r.get("url", "") for r in resources)
    )


def validate_package(package: dict) -> list[str]:
    """Problemas del paquete frente al contrato de metadatos; lista vacía si cumple."""
    import json

    problems = []
    if not re.fullmatch(r"[a-z0-9_-]{2,100}", package.get("name", "")):
        problems.append("nombre_ckan_invalido")
    for field in ("title", "notes", "author"):
        if not str(package.get(field) or "").strip():
            problems.append(f"falta_{field}")
    version = str(package.get("version", ""))
    if not re.fullmatch("[a-f0-9]{64}", version):
        problems.append("version_invalida")
    if package.get("license_id") not in set(CKAN_LICENSE_IDS.values()):
        problems.append("license_id_invalido")
    keys = [e["key"] for e in package.get("extras", [])]
    if len(keys) != len(set(keys)):
        problems.append("extras_duplicados")
    extras = {e["key"]: e["value"] for e in package.get("extras", [])}
    problems += [f"falta_extra_{k}" for k in REQUIRED_EXTRAS if not extras.get(k)]
    if extras.get("publicable") not in ("true", "false"):
        problems.append("publicable_invalido")
    if extras.get("licencia") and package.get("license_id") != ckan_license_id(extras["licencia"]):
        problems.append("license_id_no_coincide")
    try:
        evidence = json.loads(extras.get("evidencia_licencia") or "[]")
        if not evidence or not all(str(u).startswith("https://") for u in evidence):
            problems.append("evidencia_licencia_invalida")
    except ValueError:
        problems.append("evidencia_licencia_invalida")
    resources = package.get("resources", [])
    if not resources:
        problems.append("sin_recursos")
    for resource in resources:
        if not all(resource.get(k) for k in ("name", "url", "format")):
            problems.append("recurso_incompleto")
        elif version not in resource["url"]:
            problems.append("recurso_sin_version_fijada")
    text = json.dumps(package)
    credential = r'(?i)bearer\s+[a-z0-9._-]{20,}|"(authorization|api_key|apikey)"\s*:|[?&]token='
    if re.search(credential, text):
        problems.append("posible_credencial")
    if package.get("private") is False and not is_public(package):
        problems.append("publico_con_recurso_privado_o_licencia_cerrada")
    return problems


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
    puerto = int(settings.get("API_PUERTO", "8001"))
    base = (
        settings.get("API_BASE_URL", f"http://127.0.0.1:{puerto}").rstrip("/") + "/v1/privado/gold"
    )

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
            license_id=ckan_license_id(license_for(origin)["licencia"]),
            author="Observatorio EPN",
            notes=f"Fuente ecuatoriana: {origin}. "
            "Acceso privado mediante FastAPI con token Bearer y cursor. "
            + license_for(origin)["nota"],
            resources=[dict(name=key, url=url, format="JSON", url_type="api")],
        )
        package["extras"].extend(
            [
                dict(key="procedencia", value=origin),
                dict(key="claves", value=json.dumps(item["key_columns"])),
                dict(key="licencia", value=license_for(origin)["licencia"]),
                dict(key="publicable", value=str(license_for(origin)["publicable"]).lower()),
                dict(key="atribucion", value=license_for(origin)["atribucion"]),
                dict(key="evidencia_licencia", value=json.dumps(license_for(origin)["evidencia"])),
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


def sync_packages(packages: list[dict], action) -> dict:
    """Crea o actualiza paquetes en CKAN de forma idempotente.

    `action(nombre, datos)` llama a la API de acción de CKAN (`package_show`, `package_create`,
    `package_patch`) y devuelve el campo `result`, o None si el paquete no existe. Un recurso se
    identifica por su URL fijada en la versión: si ya figura, no se escribe nada. Las versiones
    anteriores se conservan como recursos históricos. Un paquete se publica solo si su licencia
    lo permite y ninguno de sus recursos apunta al canal privado del API."""
    summary = {"creados": 0, "actualizados": 0, "sin_cambios": 0}
    for package in packages:
        wanted = {**package, "private": not is_public(package)}
        current = action("package_show", {"id": package["name"]})
        if current is None:
            action("package_create", wanted)
            summary["creados"] += 1
            continue
        known = {r["url"] for r in current.get("resources", [])}
        new = [r for r in package.get("resources", []) if r["url"] not in known]
        if not new and current.get("private") == wanted["private"]:
            summary["sin_cambios"] += 1
            continue
        action(
            "package_patch",
            {
                "id": package["name"],
                "private": wanted["private"],
                "extras": package.get("extras", []),
                "resources": [*current.get("resources", []), *new],
            },
        )
        summary["actualizados"] += 1
    return summary


def ckan_action_client(base_url: str, api_key: str):
    """Cliente mínimo de la API de acción de CKAN para `sync_packages`."""
    import json
    import urllib.error
    from urllib.request import Request, urlopen

    def action(name: str, data: dict):
        request = Request(
            f"{base_url.rstrip('/')}/api/3/action/{name}",
            data=json.dumps(data).encode(),
            headers={"Content-Type": "application/json", "Authorization": api_key},
        )
        try:
            with urlopen(request, timeout=60) as response:
                return json.load(response)["result"]
        except urllib.error.HTTPError as error:
            if name == "package_show" and error.code == 404:
                return None
            raise

    return action


def dry_run_client(log: list):
    """Cliente de simulación: registra las acciones sin escribir y responde como un catálogo
    vacío, para ver qué haría la publicación antes de desplegar CKAN."""

    def action(name: str, data: dict):
        log.append({"accion": name, "paquete": data.get("id") or data.get("name")})
        return None if name == "package_show" else data

    return action
