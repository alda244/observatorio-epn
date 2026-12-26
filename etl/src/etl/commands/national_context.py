"""Fuentes oficiales de contexto nacional: TIC de hogares, personas y empresas (INEC),
contratación pública (SERCOP), MINTEL, catastros digitales del SRI y propiedad industrial
(SENADI). Cada comando registra su Bronce en MANIFEST.csv y escribe Plata de forma atómica."""

from __future__ import annotations

import json

import typer

from etl import config
from etl.common import register_bronze, write_json_atomic
from etl.fuentes.enesem_tic import process_tic


def enesem_tic() -> None:
    """Cuadros oficiales TIC 2024 y serie armonizada 2016–2024, validados contra el INEC."""
    from etl.fuentes.enesem_tic import process_tic_series

    result = {"cuadros_2024": process_tic(), "serie": process_tic_series()}
    result["proyeccion"] = _project_tic()
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _project_tic() -> dict:
    from etl.procesamiento.tic_projection import project_series

    folder = config.DATOS / "plata/historico/inec/enesem_tic"
    document = project_series(json.loads((folder / "serie.json").read_text(encoding="utf-8")))
    target = folder / "proyeccion.json"
    write_json_atomic(target, document, indent=2)
    concepts = document["conceptos"]
    return {
        "destino": str(target),
        "proyectables": sorted(k for k, c in concepts.items() if c["proyectable"]),
        "solo_historico": {k: c["motivo"] for k, c in concepts.items() if not c["proyectable"]},
    }


ENEMDU_TIC_BASE = (
    "https://www.ecuadorencifras.gob.ec/documentos/web-inec/Estadisticas_Sociales/TIC/"
)


def enemdu_tic() -> None:
    """Indicadores TIC de hogares y personas (ENEMDU, INEC) 2022–2025 desde microdatos.

    Reproduce la sintaxis oficial, valida contra los porcentajes publicados, añade la serie
    histórica publicada 2014–2020 y registra los archivos de Bronce en MANIFEST.csv."""
    from etl.fuentes.enemdu_tic import (
        INDICATORS,
        estimate_year,
        join_method,
        official_history,
        official_percentages,
        official_population,
    )

    root = config.CRUDO / "inec/enemdu_tic"
    years = sorted(int(p.name) for p in root.iterdir() if p.is_dir() and p.name.isdigit())
    note = "INEC ENEMDU módulo TIC; CC BY 4.0; nombre sin espacios ni apóstrofos; URL = carpeta "
    note += "oficial de la edición"
    registered = register_bronze(config.CRUDO / "MANIFEST.csv", [
        {"archivo": f"inec/enemdu_tic/{year}/{path.name}", "ruta": path, "corte": f"{year}-07",
         "url": f"{ENEMDU_TIC_BASE}{year}/", "nota": note}
        for year in years for path in sorted((root / str(year)).iterdir())
    ])  # fmt: skip
    workbook = next((root / str(years[-1])).glob("*Tabulados*.xlsx"))
    official = official_percentages(workbook)
    population = official_population(workbook)
    columns = (("Total", "nacional"), ("Urbana", "area"), ("Rural", "area"),
               ("Hombre", "sexo"), ("Mujer", "sexo"))  # fmt: skip
    editions, validation, population_check = {}, [], []
    for year in years:
        data = next((root / str(year)).glob("2_BDD_DATOS_ABIERTOS*.zip"))
        result = estimate_year(data)
        result["union_vivienda"] = join_method(data)
        editions[str(year)] = result
        for indicator in INDICATORS:
            for column, domain in columns:
                ours = result["indicadores"][indicator][domain].get(column)
                published = official.get(year, {}).get(indicator, {}).get(column)
                if ours and published is not None:
                    validation.append(abs(ours["valor"] - published))
                total = population.get(year, {}).get(indicator, {}).get(column)
                if ours and total:
                    gap = (total - ours["numerador_expandido"]) / ours["numerador_expandido"]
                    if abs(gap) > 0.005:
                        population_check.append({
                            "anio": year, "indicador": indicator, "columna": column,
                            "publicado": round(total), "microdatos": ours["numerador_expandido"],
                            "diferencia_relativa": round(gap, 4),
                        })  # fmt: skip
    document = {
        "fuente": "Instituto Nacional de Estadística y Censos (INEC), ENEMDU, módulo TIC (julio)",
        "pagina": "https://www.ecuadorencifras.gob.ec/tecnologias-de-la-informacion-y-comunicacion-tic/",
        "licencia": "CC-BY-4.0",
        "unidades": {k: {"indicador": v[0], "unidad": v[1]} for k, v in INDICATORS.items()},
        "metodo": "Sintaxis oficial «Indicadores de TICs y uso de internet» (igual en 2022–2025); "
        "razón ponderada con fexp; error estándar por linealización con estrato y UPM.",
        "ediciones": editions,
        "validacion_porcentajes_oficiales": {
            "comparaciones": len(validation),
            "diferencia_maxima": max(validation) if validation else None,
            "referencia": f"{workbook.name}, hoja «2. Porcentaje»",
        },
        "poblacion_publicada_distinta": population_check,
        "serie_historica_publicada": official_history(workbook),
        "limites": (
            "2022–2025 se reproducen desde microdatos. 2014–2020 son valores publicados en la hoja "
            "«3. Series», con un decimal, no reproducidos aquí; no hay edición 2021. La serie de "
            "equipamiento cae de 40,4 % (2022) a 33,1 % (2023) sin explicación en los documentos "
            "revisados. Las provincias con coeficiente de variación mayor que 15 % se marcan con "
            "precisión baja. Describe hogares y personas, no empresas."
        ),
    }
    target = config.PLATA / "historico/inec/enemdu_tic/serie.json"
    write_json_atomic(target, document, indent=1)
    summary = {"destino": str(target), "anios": years, "registrados": registered,
               "comparaciones": len(validation), "diferencia_maxima": max(validation),
               "poblaciones_distintas": len(population_check)}  # fmt: skip
    print(json.dumps(summary, ensure_ascii=False))


def sercop_national() -> None:
    """Agregado nacional de contratación pública (OCDS del SERCOP), sin usar la cohorte SCVS."""
    from etl.fuentes.sercop_nacional import ATYPICAL_RATIO, package_aggregate

    packages = sorted((config.CRUDO / "sercop").glob("releases_20[0-9][0-9].zip"))
    result = {
        "fuente": "Servicio Nacional de Contratación Pública (SERCOP), datos abiertos OCDS",
        "licencia": "CC BY 3.0 Ecuador (metadatos de cada paquete y política de publicación)",
        "unidad": "USD corrientes; conteos de procesos, adjudicaciones y contratos",
        "regla_atipicos": f"contrato con monto mayor que {ATYPICAL_RATIO} veces su adjudicación",
        "paquetes": [package_aggregate(path) for path in packages],
    }
    target = config.PLATA / "historico/sercop/nacional/agregado.json"
    write_json_atomic(target, result, indent=1)
    print(json.dumps({"destino": str(target),
                      "anios": [p["anio"] for p in result["paquetes"]],
                      "procesos": sum(p["procesos"] for p in result["paquetes"])},
                     ensure_ascii=False))  # fmt: skip


def mintel_digital_skills() -> None:
    """Registro Nacional de Habilidades Digitales (MINTEL, 2021): agregados descriptivos.

    Registra en MANIFEST.csv los recursos de Bronce y procesa solo el CSV de 2021, que no
    contiene datos personales; el recurso «2023» repite la recolección con datos personales."""
    from etl.fuentes.mintel_enhd import aggregate

    folder = config.CRUDO / "mintel/enhd"
    base = ("https://www.datosabiertos.gob.ec/dataset/1e3fe7d9-a680-46ae-b4c8-9ee202856b19/"
            "resource/")  # fmt: skip
    resources = {
        "mintel_enhd_2021-dd.csv": "f0da69cb-5c10-4b03-9aba-5ea3333557c0",
        "mintel_enhd_2021-md.csv": "ae0c39fe-4ebc-4083-913c-1d78a7beb640",
        "mintel_enhd_2021-da.csv": "e7efa68f-1e57-4fd6-93a5-cf793c38a813",
        "mintel_enhd_2023-da.xlsx": "2f939540-33c4-49eb-b7bc-5893fc1b9968",
        "mintel_enhd_2023-dd.xlsx": "dcb88c79-64f6-4658-a5b4-82441ef4cc7f",
        "mintel_enhd_2023-md.xlsx": "eb776e2d-b922-4bad-817c-a84aaf635943",
    }
    personal = ("contiene datos personales (cédula, nombre, correo, teléfono): no se procesa ni "
                "redistribuye")  # fmt: skip
    registered = register_bronze(config.CRUDO / "MANIFEST.csv", [
        {"archivo": f"mintel/enhd/{name}", "ruta": folder / name, "corte": "2021-10-14",
         "url": f"{base}{resource}/download/{name}",
         "nota": "MINTEL ENHD; licencia CC-BY-4.0 (catálogo y metadatos); "
         + (personal if name == "mintel_enhd_2023-da.xlsx" else "sin datos personales")}
        for name, resource in resources.items()
    ])  # fmt: skip
    result = aggregate(folder / "mintel_enhd_2021-da.csv")
    target = config.PLATA / "historico/mintel/enhd/2021.json"
    write_json_atomic(target, result, indent=2)
    print(json.dumps({"registrados": registered, "destino": str(target),
                      "respuestas": result["respuestas"], "grupos": result["grupos"]},
                     ensure_ascii=False))  # fmt: skip


NMCIS_BASE = ("https://www.datosabiertos.gob.ec/dataset/ec64d18d-a16f-4b31-afb1-ca20bb5c4797/"
              "resource/")  # fmt: skip
NMCIS_RESOURCES = {
    "2025-dd.csv": "8987d1e5-5213-45a3-8a31-a58dd12cb792",
    "2025-md.csv": "7bd43ef4-7ab6-4c87-b195-a88dc7f6f8b3",
    "2025-da.csv": "98600d97-7e3f-4144-81a9-511030b6417e",
    "2024-dd.csv": "cb3d72bd-cd4d-435b-9a3f-3b3ec677d242",
    "2024-md.csv": "4c8489f6-ed26-473b-9201-226b4c77ec0a",
    "2024-da.csv": "1155e012-c09e-44bd-b17b-5c29c92f4262",
    "2023-dd.ods": "ed0cd669-369a-4f6b-a172-41dc68e5ad82",
    "2023-md.ods": "75db80e4-9194-4257-8a09-1e22664f909d",
    "2023-da.csv": "ae2bcc6a-4951-4165-bcc0-bbcb4e7cfc45",
    "2022-dd.csv": "8279ad3f-5a05-4729-b298-d8a101eb772a",
    "2022-md.csv": "87afff1f-002c-4996-8cce-f45b43335d28",
    "2022-da.csv": "e21b1771-dd24-4a1a-b839-d2f763c5ee40",
    "2020-dd.csv": "df7ba855-e812-4ddd-b568-c5d0ab436a7a",
    "2020-md.csv": "ff72d7b0-7163-4366-a058-42c0c524fd1a",
    "2020-da.csv": "eb8c35d5-56e7-4f7f-8218-86007e1086cc",
}
# Ediciones cuyo porcentaje cantonal de hogares con internet no se publica (evidencia en
# `rupturas_internet` y en la auditoría de fuentes).
NMCIS_INTERNET_EXCLUDED = {
    2020: "43 de 218 cantones cambian más de 30 puntos frente a 2022 y los valores no son "
    "plausibles (Guayaquil 5,3 %, Quito 17,1 %, Girón 61,4 %): probable desalineación de filas "
    "o indicador distinto; no se publica",
}


def mintel_smart_cities() -> None:
    """Madurez de ciudades inteligentes y sostenibles (MINTEL, GAD municipales), 2020–2025.

    Registra los recursos en MANIFEST.csv, lee cada edición con su diccionario, resume las
    respuestas sí/no por pregunta, nivel, dimensión y provincia, y contrasta el porcentaje
    cantonal de hogares con internet con la ENEMDU TIC por provincia."""
    import statistics

    from etl.fuentes.mintel_nmcis import (
        INTERNET,
        dictionary,
        internet_breaks,
        read_edition,
        summarize,
    )

    folder = config.CRUDO / "mintel/nmcis"
    registered = register_bronze(config.CRUDO / "MANIFEST.csv", [
        {"archivo": f"mintel/nmcis/mintel-kpi-nmcis-{suffix}", "ruta": folder /
         f"mintel-kpi-nmcis-{suffix}", "corte": suffix[:4],
         "url": f"{NMCIS_BASE}{resource}/download/mintel-kpi-nmcis-{suffix}",
         "nota": "MINTEL NMCIS; CC BY 4.0 (ficha y metadatos MD); unidad GAD municipal; el MD "
         "trae un correo institucional de contacto que no se redistribuye"}
        for suffix, resource in NMCIS_RESOURCES.items()
    ])  # fmt: skip
    editions = {}
    for year in sorted({int(s[:4]) for s in NMCIS_RESOURCES}):
        fields = dictionary(next(folder.glob(f"mintel-kpi-nmcis-{year}-dd.*")))
        editions[year] = read_edition(folder / f"mintel-kpi-nmcis-{year}-da.csv", fields)
    household = config.PLATA / "historico/inec/enemdu_tic/serie.json"
    enemdu = json.loads(household.read_text(encoding="utf-8")) if household.is_file() else None
    summaries, contrast = {}, []
    for year, edition in editions.items():
        summary = summarize(edition)
        if year in NMCIS_INTERNET_EXCLUDED:
            summary["internet_hogares"] = {"excluido": NMCIS_INTERNET_EXCLUDED[year]}
        summaries[str(year)] = summary
        survey = (enemdu or {}).get("ediciones", {}).get(str(year))
        medians = summary["internet_hogares"].get("mediana_por_provincia", {})
        if survey and medians:
            official = survey["indicadores"]["hogares_internet"]["provincia"]
            pairs = [(medians[p], official[p]["valor"]) for p in medians if official.get(p)]
            gaps = [a - b for a, b in pairs]
            contrast.append({
                "anio": year, "provincias": len(pairs),
                "correlacion": round(statistics.correlation(*zip(*pairs, strict=True)), 3),
                "diferencia_media": round(statistics.fmean(gaps), 4),
                "nota": "mediana cantonal sin ponderar (MINTEL) frente a estimación provincial "
                "ponderada (ENEMDU): solo orienta sobre coherencia, no valida",
            })  # fmt: skip
    internet = [
        {"anio": year, "codigo_canton": r["codigo_canton"], "provincia": r["provincia"],
         "canton": r["canton"], "hogares_internet": r["internet_hogares"]}
        for year, edition in editions.items() if year not in NMCIS_INTERNET_EXCLUDED
        for r in edition["gad"] if r["internet_hogares"] is not None
    ]  # fmt: skip
    document = {
        "fuente": "Ministerio de Telecomunicaciones y de la Sociedad de la Información (MINTEL), "
        "Nivel de Madurez en Ciudades Inteligentes y Sostenibles",
        "ficha": "https://www.datosabiertos.gob.ec/dataset/"
        "nivel-de-madurez-ciudades-inteligentes-y-sostenibles",
        "licencia": "CC-BY-4.0",
        "unidad": "Gobierno autónomo descentralizado municipal (cantón)",
        "metodologia": "Encuesta declarada por cada GAD según UIT-T Y.4904 (niveles 1–5) y "
        "Y.4903 (indicadores clave). Proporción de «sí» sobre respuestas sí/no; las respuestas "
        "vacías, N/D o #N/A se cuentan aparte como sin respuesta.",
        "indicador_internet": f"{INTERNET}: porcentaje de hogares con acceso a internet; el "
        "diccionario no documenta su fuente",
        "ediciones": summaries,
        "rupturas_internet": internet_breaks(editions),
        "contraste_enemdu": contrast,
        "internet_cantones": internet,
        "limites": (
            "Respuestas declaradas por los GAD sin verificación publicada. Solo entre 36 y 74 de "
            "221 GAD responden al menos una pregunta y la tasa de respuesta es de 16 % a 33 %: "
            "las proporciones describen a quienes responden y no a todos los cantones. El "
            "cuestionario pasa de 39 a 46 preguntas en 2023, así que los niveles no son "
            "estrictamente comparables entre 2022 y 2023. MINTEL no publica un nivel alcanzado "
            "por cantón y aquí no se calcula. El porcentaje cantonal de hogares con internet "
            "queda, en mediana, 25 a 35 puntos por debajo de la ENEMDU provincial y se "
            "correlaciona poco con ella (0,24 a 0,42), aunque en las capitales provinciales los "
            "valores son parecidos. Hipótesis no verificada: podría medir conexiones fijas y no "
            "cualquier acceso. No sustituye a la ENEMDU."
        ),
    }
    target = config.PLATA / "historico/mintel/nmcis/agregado.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "registrados": registered,
                      "ediciones": {y: s["gad_con_respuesta"] for y, s in summaries.items()},
                      "cantones_internet": len(internet), "contraste": contrast},
                     ensure_ascii=False))  # fmt: skip


SRI_REGISTRIES = {
    "SRI_Prestadores_Servicios_Digitales.csv": "43a9fcea-e86a-4f99-83f2-eeb9ee750f2c",
    "SRI_PRESTADORES_SERVICIOS_DIGITALES_DD.xlsx": "aa51427c-9cdd-4817-9f37-bc03eb479ff2",
    "SRI_PRESTADORES_SERVICIOS_DIGITALES_PM.xlsx": "b405e959-bb59-4253-8f0a-248037c1d1b9",
    "SRI_MERCADOSENLINEA.csv": "4fd0da0f-6873-4505-9461-9b4271b4cb23",
    "SRI_Mercadosenlinea_DD.xlsx": "37d46ff0-29dc-402f-86b7-c78e84b1c4c1",
    "SRI_Mercadosenlinea_PM.xlsx": "a181dbe2-26fc-43da-ba3b-9d33d092cb39",
    "SRI_AGREGADORESPAGO.csv": "c0bd362d-7cee-45d7-9d5f-b360ed112a0a",
    "SRI_Agregadorespago_DD.xlsx": "9768dd21-ce8c-48eb-b94a-af86b5762e60",
    "SRI_Agregadorespago_PM.xlsx": "bd5e6af1-0cbe-4c2d-8929-7140c79ae539",
}


def sri_digital_economy() -> None:
    """Catastros del SRI de prestadores de servicios digitales, mercados en línea y
    agregadores de pago: conteos y composición, sin medir ventas."""
    from etl.fuentes.sri_digital_registries import build

    folder = config.CRUDO / "sri"
    base = "https://www.sri.gob.ec/o/sri-portlet-biblioteca-alfresco-internet/descargar/"
    registered = register_bronze(config.CRUDO / "MANIFEST.csv", [
        {"archivo": f"sri/{name}", "ruta": folder / name, "corte": "2026-12",
         "url": f"{base}{resource}/{name}",
         "nota": "SRI catastro de economía digital; CC-BY-4.0 (ficha PM); sociedades y "
         "prestadores, sin personas naturales"}
        for name, resource in SRI_REGISTRIES.items()
    ])  # fmt: skip
    document = build(folder)
    target = config.PLATA / "historico/sri/economia_digital/catastros.json"
    write_json_atomic(target, document, indent=1)
    providers = document["prestadores_servicios_digitales"]
    print(json.dumps({"destino": str(target), "registrados": registered,
                      "prestadores": providers["prestadores_distintos"],
                      "mercados_en_linea": document["mercados_en_linea"]["sociedades"],
                      "agregadores_de_pago": document["agregadores_de_pago"]["sociedades"]},
                     ensure_ascii=False))  # fmt: skip


SENADI_RESOURCES = (  # datos, diccionario y metadatos; el nombre dice «2020enero» pero llega a 2021
    "senadi_reportesolicitudesingresadaspt_2020enero.xlsx",
    "senadi_reportesolicitudesingresadaspt_dd_2020enero.xls",
    "senadi_reportesolicitudesingresadaspt_pm_2020enero.xls",
)


def senadi_patents() -> None:
    """Solicitudes de propiedad industrial presentadas al SENADI (2011–2021): conteos por año,
    residencia del titular, modalidad y sector tecnológico."""
    from etl.fuentes.senadi_patents import aggregate

    folder = config.CRUDO / "senadi/patentes"
    page = "https://www.datosabiertos.gob.ec/dataset/numero-de-solicitudes-de-patentes-de-invencion"
    registered = register_bronze(config.CRUDO / "MANIFEST.csv", [
        {"archivo": f"senadi/patentes/{name}", "ruta": folder / name, "corte": "2021-09-30",
         "url": page, "nota": "SENADI; CC-BY-4.0 (ficha PM); una fila por solicitud, sin "
         "solicitantes ni datos personales; URL = ficha del catálogo"}
        for name in SENADI_RESOURCES
    ])  # fmt: skip
    document = aggregate(folder / SENADI_RESOURCES[0])
    target = config.PLATA / "historico/senadi/patentes/agregado.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "registrados": registered,
                      "solicitudes": document["solicitudes"],
                      "anios": list(document["anios"])}, ensure_ascii=False))  # fmt: skip


def project_tic() -> None:
    """Proyección exploratoria de la serie TIC armonizada (ingenuo frente a lineal)."""
    print(json.dumps(_project_tic(), ensure_ascii=False, indent=2))


def register(app: typer.Typer) -> None:
    app.command("enesem-tic")(enesem_tic)
    app.command("enemdu-tic")(enemdu_tic)
    app.command("sercop-nacional")(sercop_national)
    app.command("mintel-enhd")(mintel_digital_skills)
    app.command("mintel-nmcis")(mintel_smart_cities)
    app.command("sri-economia-digital")(sri_digital_economy)
    app.command("senadi-patentes")(senadi_patents)
    app.command("proyectar-tic")(project_tic)
