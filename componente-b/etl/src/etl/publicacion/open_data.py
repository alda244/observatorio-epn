"""Catálogo de datos abiertos preparado en local (sin publicar en servicios externos).

Separa tres estados por producto: **elegible** (licencia abierta comprobada en la fuente oficial y
sin datos de fuentes cerradas), **preparado** (CSV, metadatos y validación generados aquí) y
**publicado** (servido en una URL pública definitiva; hoy ninguno). Que el API público responda
un dato no autoriza su redistribución: la elegibilidad depende solo de la licencia de origen.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path

from etl.publicacion.ckan import LICENSES

LICENSE_URLS = {
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC-BY-3.0-EC": "https://creativecommons.org/licenses/by/3.0/ec/",
    "CC-BY": "https://creativecommons.org/licenses/by/4.0/",
    "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
}
CLOSED_COLUMNS = {"expediente", "razon_social", "nombre"}  # selección o datos SCVS


def _inec(**extra) -> dict:
    return {
        "editor": LICENSES["INEC"]["atribucion"],
        "licencia": "CC-BY-4.0",
        "evidencia_licencia": LICENSES["INEC"]["evidencia"],
        **extra,
    }


# Productos sustantivamente distintos (no se cuentan formatos, filtros ni vistas).
DATASETS = [
    {
        "id": "inec-reem-estadisticas",
        "titulo": "Estadísticas agregadas del Registro Estadístico de Empresas (REEM)",
        "descripcion": "Agregados por año, territorio, actividad y población de empresas, "
        "calculados desde los microdatos anonimizados del REEM.",
        "temporal": "2006–2025",
        "granularidad": "Agregado por territorio, actividad y tamaño",
        "relacion": "Distinto de los tabulados oficiales: agregados propios desde microdatos.",
        **_inec(),
    },
    {
        "id": "inec-reem-tabulados",
        "titulo": "Tabulados oficiales del REEM",
        "descripcion": "Cuadros publicados por el INEC para el REEM, normalizados por cuadro, "
        "categoría y serie.",
        "temporal": "Según cada cuadro (edición vigente)",
        "granularidad": "Cuadro oficial",
        "relacion": "Misma fuente que las estadísticas REEM, contenido distinto (93 cuadros).",
        **_inec(),
    },
    {
        "id": "inec-enesem-tomo1-2024",
        "titulo": "ENESEM 2024, Tomo I: principales variables por sección CIIU",
        "descripcion": "Empresas, personal ocupado, remuneraciones, producción y otras "
        "variables del cuadro C1-A, con su reproducción desde microdatos.",
        "temporal": "2024",
        "granularidad": "Sección CIIU",
        "relacion": "Variables económicas; no se superpone con el módulo TIC.",
        **_inec(),
    },
    {
        "id": "inec-enesem-tic-cuadros-2024",
        "titulo": "ENESEM 2024, módulo TIC: cuadros oficiales",
        "descripcion": "20 cuadros oficiales de uso de TIC por sector económico y tamaño.",
        "temporal": "2024",
        "granularidad": "Sector económico y tamaño",
        "relacion": "Comparte con la serie armonizada solo el año 2024 de 13 conceptos.",
        **_inec(),
    },
    {
        "id": "inec-enesem-tic-serie-2016-2024",
        "titulo": "Serie armonizada de indicadores TIC empresariales 2016–2024",
        "descripcion": "13 conceptos equivalentes entre los cuestionarios 2016–2021 y "
        "2022–2024, expandidos con el factor de la encuesta y validados contra el cuadro 1-A.",
        "temporal": "2016–2024",
        "granularidad": "Total, sector y tamaño",
        "relacion": "Serie temporal de 7 ediciones; producto derivado de los microdatos.",
        **_inec(),
    },
    {
        "id": "inec-enemdu-tic-hogares-personas",
        "titulo": "Acceso y uso de TIC en hogares y personas, 2022–2025 (ENEMDU, INEC)",
        "descripcion": "Seis indicadores oficiales (equipamiento y acceso a internet de hogares; "
        "uso de internet, celular, teléfono inteligente y analfabetismo digital de personas) "
        "reproducidos desde microdatos con la sintaxis del INEC, por nacional, área, sexo y "
        "provincia, con error estándar, coeficiente de variación e intervalo de confianza.",
        "temporal": "julio de 2022 a julio de 2025",
        "granularidad": "Nacional, área urbana/rural, sexo y provincia",
        "relacion": "Hogares y personas; distinto de ENESEM TIC (empresas).",
        **_inec(),
    },
    {
        "id": "sri-ventas-compras-formulario-104",
        "titulo": "Ventas y compras declaradas en el formulario 104 del IVA (SRI)",
        "descripcion": "Total declarado, exportaciones, ventas por tarifa, compras e importaciones "
        "por mes, provincia, cantón y sector CIIU nivel 1, tal como los publica el SRI. Un recurso "
        "por año con licencia verificada en su ficha del catálogo nacional; 2021 se excluye porque "
        "su ficha no declara licencia.",
        "temporal": "2017–2026 (sin 2021; 2026 hasta septiembre)",
        "granularidad": "Mes, provincia, cantón y sector (agregado; sin contribuyentes)",
        "relacion": "Serie única del SRI; los años son recursos de la misma ficha, no conjuntos.",
        "editor": LICENSES["SRI"]["atribucion"],
        "licencia": "CC-BY",
        "evidencia_licencia": [
            "https://www.datosabiertos.gob.ec/dataset/ventas_compras-2024",
            "https://www.sri.gob.ec/datasets",
        ],
    },
    {
        "id": "sercop-contratacion-nacional",
        "titulo": "Contratación pública nacional por año, método y categoría (SERCOP)",
        "descripcion": "Procesos, adjudicaciones, contratos, montos en USD y proveedores distintos "
        "de todos los procesos de cada paquete OCDS anual, con la última versión de cada proceso "
        "y contratos atípicos separados.",
        "temporal": "2015–2026",
        "granularidad": "Año, método de contratación y categoría",
        "relacion": "Nacional e independiente de la cohorte SCVS.",
        "editor": LICENSES["SERCOP"]["atribucion"],
        "licencia": "CC-BY-3.0-EC",
        "evidencia_licencia": [
            "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/documentos/"
            "politica-publicacion-SERCOP-OCDS.pdf"
        ],
    },
    {
        "id": "mintel-habilidades-digitales-2021",
        "titulo": "Registro Nacional de Habilidades Digitales 2021: proporciones por tipo (MINTEL)",
        "descripcion": "Proporción de respuestas afirmativas en ocho preguntas por tipo de "
        "encuestado de un registro voluntario sin ponderadores (n = 1.291); grupos de menos de 20 "
        "respuestas suprimidos; sin datos personales.",
        "temporal": "agosto–octubre de 2021",
        "granularidad": "Tipo de encuestado",
        "relacion": "Distinto de ENESEM TIC: otra institución, población y cuestionario.",
        "editor": "Ministerio de Telecomunicaciones y de la Sociedad de la Información (MINTEL)",
        "licencia": "CC-BY-4.0",
        "evidencia_licencia": [
            "https://www.datosabiertos.gob.ec/dataset/encuesta-nacional-habilidades-digitales"
        ],
    },
    {
        "id": "mintel-ciudades-inteligentes",
        "titulo": "Madurez de ciudades inteligentes y sostenibles de los GAD municipales (MINTEL)",
        "descripcion": "Respuestas sí/no de los 221 GAD municipales a la encuesta UIT-T Y.4904 por "
        "pregunta, nivel, dimensión y provincia (2020, 2022–2025), con las respuestas faltantes "
        "contadas aparte, y porcentaje cantonal de hogares con internet declarado (2022–2025).",
        "temporal": "2020 y 2022–2025",
        "granularidad": "Pregunta, provincia y cantón",
        "relacion": "Gobiernos locales; distinto de ENEMDU TIC (hogares), ENESEM TIC (empresas) "
        "y del registro de habilidades digitales del mismo ministerio.",
        "editor": "Ministerio de Telecomunicaciones y de la Sociedad de la Información (MINTEL)",
        "licencia": "CC-BY-4.0",
        "evidencia_licencia": [
            "https://www.datosabiertos.gob.ec/dataset/"
            "nivel-de-madurez-ciudades-inteligentes-y-sostenibles"
        ],
    },
    {
        "id": "sri-catastros-economia-digital",
        "titulo": "Servicios digitales, mercados en línea y agregadores de pago (catastros SRI)",
        "descripcion": "Composición del catastro de prestadores de servicios digitales del "
        "exterior por categoría y sociedades calificadas como mercados en línea o agregadores de "
        "pago por año de inicio. Registros de retención del IVA: no miden ventas.",
        "temporal": "Corte de diciembre de 2026 (calificaciones desde 2022)",
        "granularidad": "Categoría y año de inicio",
        "relacion": "Registros administrativos del SRI; distinto del formulario 104 (ventas).",
        "editor": LICENSES["SRI"]["atribucion"],
        "licencia": "CC-BY-4.0",
        "evidencia_licencia": [
            "https://www.datosabiertos.gob.ec/dataset/sri_prestadores_servicios_digitales",
            "https://www.datosabiertos.gob.ec/dataset/catastro-mercados-en-linea",
            "https://www.datosabiertos.gob.ec/dataset/catastro-agregadores-de-pago",
        ],
    },
    {
        "id": "senadi-solicitudes-propiedad-industrial",
        "titulo": "Solicitudes de patentes, modelos de utilidad y diseños industriales (SENADI)",
        "descripcion": "Solicitudes de propiedad industrial presentadas por año, residencia del "
        "titular (Ecuador o exterior), modalidad y sector tecnológico normalizado. Cuenta "
        "solicitudes, no concesiones.",
        "temporal": "2011–2021 (2021 hasta septiembre)",
        "granularidad": "Año, residencia, modalidad y sector",
        "relacion": "Innovación; registro administrativo distinto de las encuestas TIC.",
        "editor": "Servicio Nacional de Derechos Intelectuales (SENADI)",
        "licencia": "CC-BY-4.0",
        "evidencia_licencia": [
            "https://www.datosabiertos.gob.ec/dataset/"
            "numero-de-solicitudes-de-patentes-de-invencion"
        ],
    },
    {
        "id": "senae-importaciones-tic",
        "titulo": "Importaciones de bienes TIC y totales por capítulo (SENAE, régimen general)",
        "descripcion": "Agregados de las declaraciones de importación del régimen general "
        "procesadas en flujo: totales anuales FOB y CIF, bienes TIC por categoría (aproximación a "
        "la lista OCDE por partidas), mes y país de origen, y FOB por capítulo arancelario. Sin "
        "datos de importadores.",
        "temporal": "2013–2026 (2026 parcial)",
        "granularidad": "Año o mes, categoría TIC, país de origen y capítulo HS",
        "relacion": "Comercio exterior tecnológico; contexto nacional sin vínculo con empresas.",
        "editor": "Servicio Nacional de Aduana del Ecuador (SENAE)",
        "licencia": "CC-BY-4.0",
        "evidencia_licencia": [
            "https://www.datosabiertos.gob.ec/dataset/"
            "datos-de-declaraciones-aduaneras-de-importacion-regimen-general"
        ],
    },
    {
        "id": "inec-acti-innovacion-2012-2014",
        "titulo": "Ciencia, tecnología e innovación en Ecuador 2012–2014 (INEC–SENESCYT)",
        "descripcion": "Gasto nacional en actividades de ciencia, tecnología e innovación y su "
        "relación con el PIB; gasto empresarial en I+D; empresas que realizaron actividades de "
        "innovación (incluida la adquisición de software y hardware), tipos de innovación y "
        "apoyo público, tal como los tabulados oficiales.",
        "temporal": "2012–2014 (única ronda con tabulados abiertos)",
        "granularidad": "Año o período, sector económico y tamaño de empresa",
        "relacion": "Innovación empresarial; línea base anterior a la ENESEM TIC y a SENADI.",
        "editor": LICENSES["INEC"]["atribucion"],
        "licencia": "CC-BY-4.0",
        "evidencia_licencia": [
            "https://www.ecuadorencifras.gob.ec/"
            "encuesta-nacional-de-actividades-de-ciencia-tecnologia-e-innovacion-acti/"
        ],
    },
    {
        "id": "sercop-contratacion-tecnologica",
        "titulo": "Contratación pública tecnológica clasificada por CPC (SERCOP)",
        "descripcion": "Procesos cuya mayoría de ítems tiene un CPC de hardware, redes y "
        "telecomunicaciones, software, servicios de TI o datos, con evidencia por proceso, "
        "subcategorías indicativas (IA, analítica, ciberseguridad, nube, gobierno digital), "
        "montos adjudicados y contratos atípicos marcados.",
        "temporal": "2015–2026 (2026 parcial)",
        "granularidad": "Proceso, año y categoría",
        "relacion": "Deriva de los paquetes OCDS JSON (con ítems); complementa el agregado "
        "nacional por método y categoría.",
        "editor": LICENSES["SERCOP"]["atribucion"],
        "licencia": "CC-BY-3.0-EC",
        "evidencia_licencia": [
            "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/documentos/"
            "politica-publicacion-SERCOP-OCDS.pdf"
        ],
    },
    {
        "id": "gobec-tramites-digitales",
        "titulo": "Trámites del Estado en gob.ec: disponibilidad digital por institución",
        "descripcion": "Trámites registrados en gob.ec por tipo de institución y por cantón "
        "(GAD municipales asociados por nombre): enlace a servicio en línea, trámite completo "
        "en línea, costo, requisitos y última modificación. Instantáneas fechadas; sin datos de "
        "contacto.",
        "temporal": "Instantánea del 26-12-2026 (las siguientes se comparan entre sí)",
        "granularidad": "Tipo de institución, institución y cantón",
        "relacion": "Oferta de trámites del Estado; complementa la madurez declarada de los GAD.",
        "editor": "Ministerio de Telecomunicaciones y de la Sociedad de la Información (MINTEL)",
        "licencia": "CC-BY",
        "evidencia_licencia": [
            "https://www.datosabiertos.gob.ec/dataset/tramites-institucionales-registradoes-en-gob-ec"
        ],
    },
    {
        "id": "openalex-investigacion-ia",
        "titulo": "Producción científica ecuatoriana en IA y ciencia de datos (OpenAlex)",
        "descripcion": "Trabajos con al menos un autor de una institución ecuatoriana por año: "
        "total, IA estricta (subcampo 1702) y amplia, aprendizaje automático, ciencia de datos y "
        "visión por computador, con su participación por cada mil trabajos e instituciones.",
        "temporal": "2015–2025 (consulta del 26-12-2026)",
        "granularidad": "Año e institución",
        "relacion": "Investigación; distinto de la adopción, el conocimiento declarado y las "
        "compras públicas de IA.",
        "editor": "OurResearch (OpenAlex)",
        "licencia": "CC0-1.0",
        "evidencia_licencia": ["https://help.openalex.org/hc/en-us/articles/24397285563671"],
    },
    {
        "id": "sercop-adjudicaciones-cohorte",
        "titulo": "Adjudicaciones SERCOP de las empresas de la cohorte",
        "descripcion": "Adjudicaciones y montos por año y entidad contratante.",
        "temporal": "2015–2026",
        "granularidad": "Empresa, año y entidad",
        "editor": LICENSES["SERCOP"]["atribucion"],
        "licencia": "CC-BY-3.0-EC",
        "evidencia_licencia": LICENSES["SERCOP"]["evidencia"],
        "condicion": "La selección de empresas proviene de la cohorte SCVS (sin licencia); "
        "publicar el subconjunto revela esa selección. Requiere decisión.",
    },
    {
        "id": "sri-establecimientos-cohorte",
        "titulo": "Resumen de establecimientos SRI de las empresas de la cohorte",
        "descripcion": "Establecimientos publicados, provincias y fechas por RUC.",
        "temporal": "Corte vigente",
        "granularidad": "Empresa",
        "editor": LICENSES["SRI"]["atribucion"],
        "licencia": "CC-BY",
        "evidencia_licencia": LICENSES["SRI"]["evidencia"],
        "condicion": "Licencia CC BY sin versión en el catálogo nacional y selección por la "
        "cohorte SCVS. Requiere decisión.",
    },
]


# Operación estadística o registro de origen de cada producto: el criterio estricto cuenta una
# vez cada operación (el módulo TIC es parte de la ENESEM; REEM aporta dos productos).
OPERATIONS = {
    "inec-reem-estadisticas": "REEM (INEC)",
    "inec-reem-tabulados": "REEM (INEC)",
    "inec-enesem-tomo1-2024": "ENESEM (INEC)",
    "inec-enesem-tic-cuadros-2024": "ENESEM (INEC)",
    "inec-enesem-tic-serie-2016-2024": "ENESEM (INEC)",
    "inec-enemdu-tic-hogares-personas": "ENEMDU (INEC)",
    "sri-ventas-compras-formulario-104": "Formulario 104 del IVA (SRI)",
    "sri-catastros-economia-digital": "Catastros de economía digital (SRI)",
    "sercop-contratacion-nacional": "Contratación pública OCDS (SERCOP)",
    "sercop-contratacion-tecnologica": "Contratación pública OCDS (SERCOP)",
    "mintel-habilidades-digitales-2021": "Registro de habilidades digitales (MINTEL)",
    "mintel-ciudades-inteligentes": "Madurez de ciudades inteligentes (MINTEL)",
    "senadi-solicitudes-propiedad-industrial": "Solicitudes de propiedad industrial (SENADI)",
    "senae-importaciones-tic": "Declaraciones aduaneras de importación (SENAE)",
    "inec-acti-innovacion-2012-2014": "Encuesta de Actividades de Ciencia, Tecnología e "
    "Innovación (INEC–SENESCYT)",
    "gobec-tramites-digitales": "Registro de trámites de gob.ec (MINTEL)",
    "openalex-investigacion-ia": "Índice de producción científica (OpenAlex)",
    "sercop-adjudicaciones-cohorte": "Contratación pública OCDS (SERCOP)",
    "sri-establecimientos-cohorte": "Catastro RUC (SRI)",
}
LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]", "0.0.0.0")


def counts(catalog: list[dict]) -> dict:
    """Cumplimiento del mínimo de seis conjuntos según cada criterio de conteo."""
    ready = [c for c in catalog if c["elegible"] and c["preparado"]]
    editors = {m["id"]: m["editor"] for m in DATASETS}
    operations = sorted({OPERATIONS[c["identificador"]] for c in ready})
    institutions = sorted({editors[c["identificador"]] for c in ready})
    return {
        "productos": len(ready),
        "recursos": sum(len(c.get("recursos") or ["datos.csv"]) for c in ready),
        "operaciones": len(operations),
        "instituciones": len(institutions),
        "detalle_operaciones": operations,
        "detalle_instituciones": institutions,
        "minimo_requerido": 6,
        "nota": "Los recursos no cuentan como conjuntos; el criterio (productos u operaciones) lo "
        "decide el estudiante con el tutor.",
    }


def verify_publication(target: Path, base_url: str, get: Callable[[str], tuple[int, bytes]]):
    """Comprueba en `base_url` cada recurso preparado: respuesta 200 y SHA-256 igual al de los
    metadatos. Solo cuenta como publicación una URL que no sea local."""
    from urllib.parse import urlparse

    summary = json.loads((target / "catalogo.json").read_text(encoding="utf-8"))
    host = urlparse(base_url).hostname or ""
    external = urlparse(base_url).scheme == "https" and host not in LOCAL_HOSTS
    results = []
    for entry in summary["conjuntos"]:
        if not (entry["elegible"] and entry["preparado"]):
            continue
        dataset = entry["identificador"]
        meta = json.loads((target / dataset / "metadatos.json").read_text(encoding="utf-8"))
        files = [(d["archivo"], d["sha256"]) for d in meta.get("distribuciones", [])]
        if meta.get("distribucion"):
            files.append((meta["distribucion"]["archivo"], meta["distribucion"]["sha256"]))
        parts = meta.get("distribuciones") or [meta.get("distribucion") or {}]
        rows_by_file = {d.get("archivo"): d.get("filas") for d in parts}
        failures = []
        for item in meta.get("formatos", []):  # Parquet y JSON: disponibles e íntegros
            status, body = get(f"{base_url.rstrip('/')}/{dataset}/{item['archivo']}")
            if status != 200 or hashlib.sha256(body).hexdigest() != item["sha256"]:
                failures.append({"archivo": item["archivo"], "problema": f"HTTP {status}"
                                 if status != 200 else "SHA-256 distinto"})  # fmt: skip
        for name, digest in files:
            status, body = get(f"{base_url.rstrip('/')}/{dataset}/{name}")
            if status != 200:
                failures.append({"archivo": name, "problema": f"HTTP {status}"})
            elif hashlib.sha256(body).hexdigest() != digest:
                failures.append({"archivo": name, "problema": "SHA-256 distinto"})
            else:  # lectura de consumidor: CSV válido y mismas filas que los metadatos
                rows = list(csv.reader(io.StringIO(body.decode("utf-8"))))
                expected = rows_by_file.get(name)
                if not rows or (expected is not None and len(rows) - 1 != expected):
                    failures.append({"archivo": name, "problema": "filas distintas"})
        results.append({"conjunto": dataset, "operacion": OPERATIONS[dataset],
                        "recursos": len(files), "formatos": len(meta.get("formatos", [])),
                        "fallos": failures,
                        "verificado": not failures})  # fmt: skip
    verified = [r for r in results if r["verificado"]]
    operations = {r["operacion"] for r in verified}
    return {
        "base_url": base_url,
        "url_externa_https": external,
        "conjuntos_verificados": len(verified),
        "operaciones_verificadas": len(operations),
        "publicados_verificables": len(verified) if external else 0,
        "cumple_minimo_de_seis": external and len(verified) >= 6,
        "conjuntos": results,
    }


def ckan_package(meta: dict, base_url: str) -> dict:
    """Paquete CKAN (privado) de un conjunto preparado, con versión fijada por su huella, para
    validarlo con el mismo contrato que los paquetes Gold (`ckan.validate_package`)."""
    from etl.publicacion.ckan import ckan_license_id

    parts = meta.get("distribuciones") or [meta["distribucion"]]
    version = _sha("|".join(sorted(d["sha256"] for d in parts)))
    url = f"{base_url.rstrip('/')}/{meta['identificador']}"
    extras = {
        "filas": str(sum(d["filas"] for d in parts)), "procedencia": json.dumps(
            meta.get("procedencia"), ensure_ascii=False, default=str)[:900],
        "claves": "sin claves de empresa (agregados o procesos públicos)",
        "licencia": meta["licencia"], "publicable": "true", "atribucion": meta["atribucion"],
        "evidencia_licencia": json.dumps(meta["evidencia_licencia"]),
    }  # fmt: skip
    return {
        "name": meta["identificador"], "title": meta["titulo"], "notes": meta["descripcion"],
        "author": meta["editor"], "version": version,
        "license_id": ckan_license_id(meta["licencia"]), "private": True,
        "extras": [{"key": k, "value": v} for k, v in extras.items()],
        "resources": [{"name": d["archivo"], "format": d.get("formato", "CSV"),
                       "url": f"{url}/{d['archivo']}?version={version}"}
                      for d in [*parts, *meta.get("formatos", [])]],
    }  # fmt: skip


def dcat_catalog(target: Path, base_url: str) -> dict:
    """Catálogo DCAT (JSON-LD) de los conjuntos preparados con URLs absolutas en `base_url`,
    apto para que un catálogo nacional lo coseche una vez desplegado."""
    summary = json.loads((target / "catalogo.json").read_text(encoding="utf-8"))
    datasets = []
    for entry in summary["conjuntos"]:
        if not (entry["elegible"] and entry["preparado"]):
            continue
        meta = json.loads((target / entry["identificador"] / "metadatos.json").read_text("utf-8"))
        parts = meta.get("distribuciones") or [meta["distribucion"]]
        url = f"{base_url.rstrip('/')}/{entry['identificador']}"
        datasets.append({
            "@type": "dcat:Dataset", "dct:identifier": meta["identificador"],
            "dct:title": meta["titulo"], "dct:description": meta["descripcion"],
            "dct:publisher": {"@type": "foaf:Organization", "foaf:name": meta["editor"]},
            "dct:license": meta["licencia_url"], "dct:temporal": meta["cobertura_temporal"],
            "dct:spatial": meta["cobertura_espacial"], "dcat:keyword": [OPERATIONS[entry[
                "identificador"]]],
            "dcat:contactPoint": {"@type": "vcard:Organization",
                                  "vcard:fn": "Observatorio EPN, Componente B"},
            "dcat:distribution": [{
                "@type": "dcat:Distribution", "dct:title": d["archivo"],
                "dcat:accessURL": f"{url}/{d['archivo']}", "dct:format": d.get("formato", "CSV"),
                "dcat:downloadURL": f"{url}/{d['archivo']}",
                "dcat:mediaType": MEDIA[d.get("formato", "CSV")].split(";")[0],
                "dcat:byteSize": d["bytes"], "spdx:checksum": {
                    "spdx:algorithm": "spdx:checksumAlgorithm_sha256",
                    "spdx:checksumValue": d["sha256"]},
                "dct:license": LICENSE_URLS.get(d.get("licencia", meta["licencia"]),
                                                meta["licencia_url"]),
            } for d in [*parts, *meta.get("formatos", [])]],
        })  # fmt: skip
    return {
        "@context": {"dcat": "http://www.w3.org/ns/dcat#", "dct": "http://purl.org/dc/terms/",
                     "vcard": "http://www.w3.org/2006/vcard/ns#",
                     "foaf": "http://xmlns.com/foaf/0.1/", "spdx": "http://spdx.org/rdf/terms#"},
        "@type": "dcat:Catalog", "dct:title": "Observatorio EPN: datos abiertos",
        "dct:issued": summary["preparado_en"], "dcat:dataset": datasets,
    }  # fmt: skip


JSON_MAX_ROWS = 50_000
JSON_MAX_CSV_BYTES = 2_000_000  # el JSON ocupa unas 4 veces el CSV; Parquet cubre lo grande
MEDIA = {"CSV": "text/csv; charset=utf-8", "Parquet": "application/vnd.apache.parquet",
         "JSON": "application/json"}  # fmt: skip


def alternate_formats(
    folder: Path, csv_name: str, columns: list[str], rows: list[list]
) -> list[dict]:
    """Parquet (siempre) y JSON (hasta JSON_MAX_ROWS filas) derivados del mismo CSV, con su
    SHA-256 de bytes. Mismas filas y columnas; el CSV sigue siendo la referencia."""
    import pandas as pd

    stem = Path(csv_name).stem
    frame = pd.DataFrame(rows, columns=columns)
    for column in frame.columns:  # columnas mixtas (número y texto) se guardan como texto
        if frame[column].dtype == object and frame[column].map(type).nunique() > 1:
            frame[column] = frame[column].map(lambda v: None if v is None else str(v))
    outputs = []
    parquet = folder / f"{stem}.parquet"
    frame.to_parquet(parquet, index=False, compression="zstd")
    outputs.append(("Parquet", parquet))
    small = (folder / csv_name).stat().st_size <= JSON_MAX_CSV_BYTES
    if len(rows) <= JSON_MAX_ROWS and small:
        target = folder / f"{stem}.json"
        records = [dict(zip(columns, row, strict=True)) for row in rows]
        target.write_text(json.dumps(records, ensure_ascii=False, default=str), encoding="utf-8")
        outputs.append(("JSON", target))
    return [{"archivo": path.name, "formato": kind, "tipo_medio": MEDIA[kind],
             "bytes": path.stat().st_size,
             "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "filas": len(rows),
             "deriva_de": csv_name} for kind, path in outputs]  # fmt: skip


def _remove_unlisted(folder: Path, meta: dict) -> None:
    """Borra los derivados regenerables del conjunto que ya no nombran sus metadatos."""
    listed = {"metadatos.json", meta.get("diccionario") or "diccionario.csv"}
    listed |= {d["archivo"] for d in meta.get("distribuciones", [])}
    listed |= {d["archivo"] for d in meta.get("formatos", [])}
    if meta.get("distribucion"):
        listed.add(meta["distribucion"]["archivo"])
    for path in folder.iterdir():
        if path.is_file() and path.name not in listed and path.suffix in (".json", ".parquet",
                                                                           ".csv"):  # fmt: skip
            path.unlink()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def to_csv(columns: list[str], rows: list[list]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return buffer.getvalue()


def validate(meta: dict, columns: list[str], rows: list[list], csv_text: str) -> list[str]:
    """Problemas del conjunto preparado; lista vacía si cumple."""
    problems = []
    if meta.get("condicion"):
        problems.append("condicionado")
    if meta["licencia"] not in LICENSE_URLS:
        problems.append("licencia_no_abierta")
    if not meta.get("evidencia_licencia") or not all(
        u.startswith("https://") for u in meta["evidencia_licencia"]
    ):
        problems.append("sin_evidencia_de_licencia")
    if not columns or len(set(columns)) != len(columns):
        problems.append("esquema_invalido")
    if CLOSED_COLUMNS & set(columns):
        problems.append("columnas_de_fuente_cerrada")
    if not rows:
        problems.append("sin_filas")
    if any(len(r) != len(columns) for r in rows):
        problems.append("filas_irregulares")
    reread = list(csv.reader(io.StringIO(csv_text)))
    if reread[0] != columns or len(reread) - 1 != len(rows):
        problems.append("csv_no_coincide_con_la_fuente")
    if meta.get("filas_fuente") is not None and meta["filas_fuente"] != len(rows):
        problems.append("conteo_distinto_de_la_fuente")
    return problems


def metadata(meta: dict, columns: list[str], rows: list[list], csv_text: str) -> dict:
    """Metadatos con correspondencia DCAT (dct:title, dct:license, dcat:distribution…)."""
    return {
        "identificador": meta["id"],
        "titulo": meta["titulo"],
        "descripcion": meta["descripcion"],
        "editor": meta["editor"],
        "licencia": meta["licencia"],
        "licencia_url": LICENSE_URLS.get(meta["licencia"]),
        "evidencia_licencia": meta["evidencia_licencia"],
        "atribucion": f"Fuente: {meta['editor']}. Procesado por el Observatorio EPN.",
        "cobertura_temporal": meta["temporal"],
        "cobertura_espacial": "Ecuador",
        "granularidad": meta["granularidad"],
        "procedencia": meta.get("procedencia"),
        "preparado_en": date.today().isoformat(),
        "esquema": [{"nombre": c} for c in columns],
        "distribucion": {
            "formato": "CSV",
            "tipo_medio": "text/csv; charset=utf-8",
            "archivo": "datos.csv",
            "bytes": len(csv_text.encode("utf-8")),
            "sha256": _sha(csv_text),
            "filas": len(rows),
            "url_descarga": None,
        },
        "estado": {"elegible": not meta.get("condicion"), "preparado": True, "publicado": False},
        "relacion_con_otros_conjuntos": meta.get("relacion"),
    }


def _prepare_resources(meta: dict, loaded: dict, folder: Path) -> dict:
    """Ficha con varios recursos (por ejemplo, un CSV por año) y su diccionario."""
    folder.mkdir(parents=True, exist_ok=True)
    distributions, problems, formats = [], [], []
    for resource in loaded["recursos"]:
        text = to_csv(resource["columnas"], resource["filas"])
        issues = validate(meta | {"filas_fuente": resource["filas_fuente"]},
                          resource["columnas"], resource["filas"], text)  # fmt: skip
        problems += [f"{resource['archivo']}: {i}" for i in issues]
        (folder / resource["archivo"]).write_text(text, encoding="utf-8")
        formats += alternate_formats(folder, resource["archivo"], resource["columnas"],
                                     resource["filas"])  # fmt: skip
        distributions.append({
            "archivo": resource["archivo"], "formato": "CSV",
            "tipo_medio": "text/csv; charset=utf-8",
            "bytes": len(text.encode("utf-8")), "sha256": _sha(text),
            "filas": len(resource["filas"]), "periodo": resource["periodo"],
            "licencia": resource["licencia"], "corte": resource.get("corte"),
            "origen_sha256": resource.get("origen_sha256"), "url_descarga": None,
        })  # fmt: skip
    dictionary = to_csv(["campo", "definicion"], loaded["diccionario"])
    (folder / "diccionario.csv").write_text(dictionary, encoding="utf-8")
    described = {
        "identificador": meta["id"], "titulo": meta["titulo"], "descripcion": meta["descripcion"],
        "editor": meta["editor"], "licencia": meta["licencia"],
        "licencia_url": LICENSE_URLS.get(meta["licencia"]),
        "evidencia_licencia": meta["evidencia_licencia"],
        "atribucion": f"Fuente: {meta['editor']}. Procesado por el Observatorio EPN.",
        "cobertura_temporal": meta["temporal"], "cobertura_espacial": "Ecuador",
        "granularidad": meta["granularidad"], "metodologia": loaded.get("metodologia"),
        "procedencia": loaded.get("procedencia"), "exclusiones": loaded.get("exclusiones"),
        "preparado_en": date.today().isoformat(), "diccionario": "diccionario.csv",
        "distribuciones": distributions, "formatos": formats,
        "estado": {"elegible": True, "preparado": not problems, "publicado": False},
        "relacion_con_otros_conjuntos": meta.get("relacion"),
    }  # fmt: skip
    (folder / "metadatos.json").write_text(
        json.dumps(described, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    _remove_unlisted(folder, described)
    return {
        "elegible": True, "preparado": not problems, "publicado": False,
        "filas": sum(d["filas"] for d in distributions),
        "recursos": [d["archivo"] for d in distributions], "problemas": problems,
    }  # fmt: skip


def _fingerprints(catalog: list[dict], target: Path) -> dict[str, str]:
    """Huella por conjunto preparado: SHA-256 de sus recursos según sus metadatos."""
    result = {}
    for entry in catalog:
        meta_file = target / entry["identificador"] / "metadatos.json"
        if not (entry.get("preparado") and meta_file.is_file()):
            continue
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        parts = meta.get("distribuciones") or [meta.get("distribucion") or {}]
        result[entry["identificador"]] = _sha("|".join(sorted(d.get("sha256", "") for d in parts)))
    return result


def catalog_history(previous: dict, catalog: list[dict], target: Path) -> list[dict]:
    """Historial de versiones del catálogo: se añade una entrada solo si cambia algún conjunto
    (alta, baja o recurso con otra huella)."""
    history = list(previous.get("historial", []))
    current = _fingerprints(catalog, target)
    before = history[-1]["huellas"] if history else {}
    if current != before:
        history.append({
            "fecha": date.today().isoformat(),
            "altas": sorted(set(current) - set(before)),
            "bajas": sorted(set(before) - set(current)),
            "modificados": sorted(k for k in set(current) & set(before)
                                  if current[k] != before[k]),
            "huellas": current,
        })  # fmt: skip
    return history


def prepare(loaders: dict[str, Callable[[], tuple[list[str], list[list], dict]]], target: Path):
    """Genera CSV, metadatos y validación de los conjuntos elegibles con cargador."""
    target.mkdir(parents=True, exist_ok=True)
    catalog = []
    for meta in DATASETS:
        entry = {
            "identificador": meta["id"],
            "titulo": meta["titulo"],
            "licencia": meta["licencia"],
        }
        if meta.get("condicion") or meta["id"] not in loaders:
            entry |= {
                "elegible": False,
                "preparado": False,
                "publicado": False,
                "motivo": meta.get("condicion", "Sin cargador"),
            }
            catalog.append(entry)
            continue
        loaded = loaders[meta["id"]]()
        if isinstance(loaded, dict):
            entry |= _prepare_resources(meta, loaded, target / meta["id"])
            catalog.append(entry)
            continue
        columns, rows, source = loaded
        full = meta | source
        text = to_csv(columns, rows)
        problems = validate(full, columns, rows, text)
        folder = target / meta["id"]
        folder.mkdir(exist_ok=True)
        (folder / "datos.csv").write_text(text, encoding="utf-8")
        described = metadata(full, columns, rows, text)
        described["formatos"] = alternate_formats(folder, "datos.csv", columns, rows)
        (folder / "metadatos.json").write_text(
            json.dumps(described, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        _remove_unlisted(folder, described)
        entry |= {
            "elegible": True,
            "preparado": not problems,
            "publicado": False,
            "filas": len(rows),
            "sha256": described["distribucion"]["sha256"],
            "problemas": problems,
        }
        catalog.append(entry)
    previous_file = target / "catalogo.json"
    previous = (
        json.loads(previous_file.read_text(encoding="utf-8")) if previous_file.is_file() else {}
    )
    summary = {
        "preparado_en": date.today().isoformat(),
        "nota": "Preparado en local; ningún conjunto está publicado en un servicio externo.",
        "historial": catalog_history(previous, catalog, target),
        "conjuntos": catalog,
        "elegibles": sum(1 for c in catalog if c["elegible"]),
        "preparados": sum(1 for c in catalog if c["preparado"]),
        "publicados": 0,
        "conteo": counts(catalog),
    }
    (target / "catalogo.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary
