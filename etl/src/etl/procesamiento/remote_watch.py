"""Detección de ediciones nuevas en las fuentes externas, sin descargar datos.

Cada fuente declara cómo puede actualizarse:
- **automática**: el observatorio puede consultarla y procesarla sin intervención (API abierta);
- **detección automática y descarga manual**: se detecta la edición nueva, pero la descarga
  exige un navegador, un archivo grande o una revisión previa del esquema;
- **manual**: no hay metadatos legibles por máquina; se revisa a mano.

Las comprobaciones son de solo lectura (metadatos CKAN, HEAD de carpetas anuales) y cualquier
error de red queda registrado por fuente sin detener el resto.
"""

from __future__ import annotations

import json
from collections.abc import Callable

CKAN = "https://www.datosabiertos.gob.ec/api/3/action/package_show?id="
DETECT = "deteccion_automatica_descarga_manual"
SOURCES = [
    {"fuente": "MINTEL, ciudades inteligentes", "modo": DETECT,
     "ckan": "nivel-de-madurez-ciudades-inteligentes-y-sostenibles", "prefijo": "mintel/nmcis/"},
    {"fuente": "MINTEL, habilidades digitales", "modo": DETECT,
     "ckan": "encuesta-nacional-habilidades-digitales", "prefijo": "mintel/enhd/"},
    {"fuente": "SRI, prestadores de servicios digitales", "modo": DETECT,
     "ckan": "sri_prestadores_servicios_digitales", "prefijo": "sri/SRI_P"},
    {"fuente": "SRI, mercados en línea", "modo": DETECT,
     "ckan": "catastro-mercados-en-linea", "prefijo": "sri/SRI_M"},
    {"fuente": "SRI, agregadores de pago", "modo": DETECT,
     "ckan": "catastro-agregadores-de-pago", "prefijo": "sri/SRI_A"},
    {"fuente": "SENADI, solicitudes", "modo": DETECT,
     "ckan": "numero-de-solicitudes-de-patentes-de-invencion", "prefijo": "senadi/"},
    {"fuente": "SRI, ventas y compras (ficha del año siguiente)",
     "modo": DETECT, "ckan_anual": "ventas_compras-{anio}",
     "prefijo": "sri/ventas/"},
    {"fuente": "INEC, ENEMDU TIC (carpeta del año siguiente)",
     "modo": DETECT,
     "carpeta_anual": "https://www.ecuadorencifras.gob.ec/documentos/web-inec/"
                      "Estadisticas_Sociales/TIC/{anio}/", "prefijo": "inec/enemdu_tic/"},
    {"fuente": "SENAE, importaciones del régimen general", "modo": "automatica",
     "ckan": "316bc1cf-2fbc-4ac5-80c3-f795b732c356", "prefijo": "senae/", "formatos": [".csv"],
     "nota": "etl historico senae-importaciones procesa en flujo solo los CSV nuevos"},
    {"fuente": "Common Crawl, grafo de dominios .ec", "modo": "automatica",
     "comando": "descubrir-sitios-commoncrawl", "prefijo": "commoncrawl/"},
    {"fuente": "Sitios corporativos verificados (perfiles y PDF)", "modo": "automatica",
     "comando": "procesar-documentos-web", "prefijo": "web/"},
    {"fuente": "OpenAlex", "modo": "automatica", "comando": "openalex-ia", "prefijo": "openalex/"},
    {"fuente": "gob.ec, trámites", "modo": "automatica", "comando": "registrar-gobec",
     "prefijo": "gobec/"},
    {"fuente": "SERCOP, OCDS anual", "modo": DETECT, "prefijo": "sercop/",
     "nota": "paquetes anuales grandes; se comparan con vigilar-fuentes al registrarlos"},
    {"fuente": "SCVS, ranking y estados financieros", "modo": "manual", "prefijo": "scvs/",
     "nota": "sin metadatos legibles; nueva edición anual con aprobación de Gold"},
    {"fuente": "INEC, REEM y ENESEM", "modo": "manual", "prefijo": "inec/",
     "nota": "sin metadatos legibles; vigilar-fuentes detecta archivos nuevos al registrarlos"},
    {"fuente": "BCE, cuentas nacionales", "modo": "manual", "prefijo": "bce/",
     "nota": "derechos reservados"},
]  # fmt: skip


def _known(resource: dict, known_urls: set[str], names: set[str]) -> bool:
    url = str(resource.get("url") or "")
    return (url in known_urls or url.rsplit("/", 1)[-1].lower() in names
            or any(resource.get("id", "-") in u for u in known_urls))  # fmt: skip


def check(
    sources: list[dict],
    known_urls: set[str],
    known_paths: set[str],
    get_json: Callable[[str], dict],
    head: Callable[[str], int],
    next_year: int,
) -> list[dict]:
    """Estado de cada fuente: recursos del catálogo no registrados aún o edición anual nueva."""
    results = []
    names = {p.rsplit("/", 1)[-1].lower() for p in known_paths}
    for source in sources:
        entry = {k: source[k] for k in ("fuente", "modo")}
        try:
            if "ckan" in source:
                package = get_json(CKAN + source["ckan"])["result"]
                resources = [r for r in package.get("resources", [])
                             if not source.get("formatos") or str(r.get("url") or "").lower()
                             .endswith(tuple(source["formatos"]))]  # fmt: skip
                unknown = [
                    r.get("name") or r.get("url")
                    for r in resources
                    if not _known(r, known_urls, names)
                ]
                entry |= {"recursos_en_catalogo": len(resources), "modificado_en_catalogo":
                          package.get("metadata_modified", "")[:10],
                          "recursos_no_registrados": unknown[:10],
                          "edicion_nueva": bool(unknown)}  # fmt: skip
            elif "ckan_anual" in source:
                name = source["ckan_anual"].format(anio=next_year)
                exists = get_json(CKAN + name).get("success", False)
                entry |= {"ficha_consultada": name, "edicion_nueva": bool(exists)}
            elif "carpeta_anual" in source:
                url = source["carpeta_anual"].format(anio=next_year)
                status = head(url)
                entry |= {"url": url, "codigo": status, "edicion_nueva": status == 200}
            else:
                entry |= {"nota": source.get("nota") or f"etl historico {source['comando']}"}
            entry["registrado_en_bronce"] = any(p.startswith(source.get("prefijo", "\0"))
                                                for p in known_paths)  # fmt: skip
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
            entry |= {"error": type(error).__name__, "edicion_nueva": None}
        results.append(entry)
    return results
