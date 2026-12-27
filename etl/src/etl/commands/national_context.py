"""Fuentes oficiales de contexto nacional: TIC de hogares, personas y empresas (INEC),
contratación pública (SERCOP), MINTEL, catastros digitales del SRI y propiedad industrial
(SENADI). Cada comando registra su Bronce en MANIFEST.csv y escribe Plata de forma atómica."""

from __future__ import annotations

import json
import time
from collections import Counter, defaultdict
from typing import Annotated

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
        ICT_INDICATORS,
        INDICATORS,
        PUBLICATION,
        TALENT_INDICATORS,
        estimate_ict,
        estimate_talent,
        estimate_year,
        join_method,
        official_history,
        official_percentages,
        official_population,
        pooled_talent_units,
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
    editions, validation, population_check, specialists = {}, [], [], {}
    talent, talent_paths = {}, {}
    for year in years:
        data = next((root / str(year)).glob("2_BDD_DATOS_ABIERTOS*.zip"))
        result = estimate_year(data)
        specialists[str(year)] = estimate_ict(data)
        talent[str(year)] = estimate_talent(data)
        talent_paths[year] = data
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
        "talento_tic": {
            "indicadores": {k: v[0] for k, v in TALENT_INDICATORS.items()},
            "ediciones": talent,
            "agrupado_2022_2025": estimate_talent(rows=pooled_talent_units(talent_paths)),
            "criterio_publicacion": PUBLICATION
            | {"regla": "no publicable si n < 30 o CV > 30 %; referencial si CV > 15 %"},
            "limites": "Especialistas TIC del núcleo frente al resto de las personas ocupadas. El "
            "agrupado 2022–2025 subestima el error estándar porque el panel rotativo repite "
            "hogares. Códigos de instrucción, sector e ingreso según la clasificación estándar de "
            "la ENEMDU; el ingreso excluye «no informa» (999999) y negativos. Asociaciones "
            "descriptivas, no efectos causales de la ocupación.",
        },
        "especialistas_tic": {
            "indicadores": ICT_INDICATORS,
            "definicion": "Ocupación CIUO-08 (p41) de las personas ocupadas: núcleo 133, 251, "
            "252, 351, 352; amplia, además 2152, 2153, 2166, 2356, 2434, 3114 y 742 (definición "
            "de especialistas TIC de Eurostat y la OCDE).",
            "ediciones": specialists,
            "limites": "Unos 100 especialistas en cada muestra: coeficientes de variación de 16 % "
            "a 30 %, precisión baja; sin desagregación provincial. Indicador propio desde "
            "microdatos, no publicado por el INEC.",
        },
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


SERCOP_PORTAL = "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos"


def sercop_technology(
    trabajadores: int = typer.Option(6, min=1, max=12, help="Procesos en paralelo"),
) -> None:
    """Contratación pública tecnológica desde los paquetes OCDS JSON (CPC por ítem).

    Escribe en Plata indicadores, procesos con evidencia, la relación privada proceso–proveedor
    (no se sirve) y una muestra estratificada para validación humana con las etiquetas vacías
    (`muestra_validacion.csv`; su copia fechada en la documentación es evidencia, no salida)."""
    import csv
    from concurrent.futures import ProcessPoolExecutor

    from etl.fuentes.sercop_technology import (
        FLAGS,
        TECH_CPC,
        market_structure,
        process_package,
        summarize,
        validation_sample,
    )

    folder = config.CRUDO / "sercop/json"
    packages_paths = sorted(folder.glob("releases_20[0-9][0-9].zip"))
    registered = register_bronze(config.CRUDO / "MANIFEST.csv", [
        {"archivo": f"sercop/json/{p.name}", "ruta": p, "corte": p.stem[-4:], "url": SERCOP_PORTAL,
         "nota": "SERCOP OCDS JSON anual; CC BY 3.0 Ecuador; incluye ítems con CPC"}
        for p in packages_paths
    ])  # fmt: skip
    with ProcessPoolExecutor(max_workers=trabajadores) as pool:
        packages = sorted(pool.map(process_package, packages_paths), key=lambda p: p["anio"])
    records = [r for p in packages for r in p["registros"]]
    summary = summarize(packages)
    principal = [r for r in records if r["alcance"] == "principal"]
    complete = [p["anio"] for p in packages if p["anio"] < 2026]
    last = max(complete)
    entities: dict = {}
    for record in principal:
        if record["anio"] == last:
            entry = entities.setdefault(record["entidad"], [0, 0.0])
            entry[0] += 1
            entry[1] += float(record["monto_adjudicado"])
    examples = {
        flag: [{k: r[k] for k in ("ocid", "anio", "entidad", "descripcion", "categoria",
                                  "monto_adjudicado")}
               for r in sorted((r for r in principal if flag in r["banderas"]),
                               key=lambda r: (r["anio"], r["ocid"]), reverse=True)[:8]]
        for flag in FLAGS
    }  # fmt: skip
    atypical = {k: sum(p["atipicos"].get(k, 0) for p in packages)
                for k in ("contratos", "adjudicacion_por_cantidad")}  # fmt: skip
    target = config.PLATA / "historico/sercop/tecnologia"
    sample = validation_sample(records)
    document = {
        "fuente": "SERCOP, paquetes OCDS JSON anuales (ítems con CPC)",
        "licencia": "CC BY 3.0 Ecuador",
        "unidad": "Procesos de contratación; montos en USD corrientes",
        "metodo": {
            "cpc_tecnologico": TECH_CPC,
            "principal": "al menos la mitad de los ítems con CPC tecnológico",
            "subcategorias": {k: v.pattern for k, v in FLAGS.items()},
            "montos": "adjudicado = valor corregido o monto de la adjudicación; contratado sin "
            "contratos atípicos (mayores que 10 veces su adjudicación); sin gasto ejecutado "
            "porque el SERCOP no publica la ejecución",
        },
        "paquetes": [
            {
                k: p[k]
                for k in ("anio", "archivo", "procesos", "procesos_sin_items_en_tender", "atipicos")
            }
            for p in packages
        ],  # fmt: skip
        **summary,
        "entidades_principales": {
            "anio": last,
            "filas": [
                {"entidad": k, "procesos": v[0], "monto_adjudicado_usd": round(v[1], 2)}
                for k, v in sorted(entities.items(), key=lambda kv: -kv[1][1])[:15]
            ],
        },  # fmt: skip
        "ejemplos_por_subcategoria": examples,
        "estructura_de_mercado": market_structure(records),
        "verificacion_atipicos": atypical
        | {
            "lectura": "Contrato mayor que 10 veces su adjudicación en todos los procesos JSON; "
            "«adjudicacion_por_cantidad» cuenta los que equivalen a la adjudicación por la "
            "cantidad de un ítem o la suma de cantidades (±0,1 %). La igualdad numérica es "
            "consistente con registrar el total multiplicado por la cantidad, pero no demuestra el "
            "error: confirmarlo exige el contrato firmado o la respuesta del SERCOP."
        },
        "muestra_validacion": {
            "filas": len(sample),
            "estratos": dict(Counter(r["estrato"] for r in sample)),
            "estado": "sin etiquetar (requiere revisión humana)",
        },
        "limites": (
            "La categoría proviene del CPC que la entidad asignó a cada ítem; un CPC mal "
            "elegido produce un error que solo la revisión humana detecta. Las subcategorías "
            "(IA, analítica, ciberseguridad, nube, gobierno digital) se basan en palabras clave "
            "y son indicativas. 2026 es parcial. No hay gasto ejecutado publicado."
        ),
    }
    write_json_atomic(target / "indicadores.json", document, indent=1)
    columns = ["ocid", "anio", "fecha", "entidad", "alcance", "grupo", "categoria", "banderas",
               "cpc_evidencia", "items", "items_tecnologicos", "monto_adjudicado",
               "monto_contratado", "contrato_atipico", "atipico_por_cantidad", "revisar",
               "descripcion"]  # fmt: skip
    temp = target / "procesos.csv.tmp"
    with temp.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(columns)
        for record in records:
            if record["alcance"]:
                writer.writerow([" ".join(record[c]) if isinstance(record[c], list)
                                 else record[c] for c in columns])  # fmt: skip
    temp.replace(target / "procesos.csv")
    write_json_atomic(target / "proveedores_privado.json", [
        {k: r[k] for k in ("ocid", "anio", "grupo", "categoria", "monto_adjudicado",
                           "contrato_atipico", "proveedores")}
        for r in principal
    ], indent=None)  # fmt: skip
    with (target / "muestra_validacion.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(sample[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(sample)
    print(json.dumps({"destino": str(target), "registrados": registered,
                      "procesos": sum(p["procesos"] for p in packages),
                      "tecnologicos": len(principal), "muestra": len(sample),
                      "atipicos": atypical}, ensure_ascii=False))  # fmt: skip


GOBEC_AGENT = "ObservatorioEPN/1.0 (investigacion academica; contacto en epn.edu.ec)"


def register_gobec(
    forzar: bool = typer.Option(False, help="Repite la instantánea de hoy si ya existe"),
    pausa: float = typer.Option(2.0, min=1.0, help="Segundos entre páginas"),
) -> None:
    """Instantánea fechada de los trámites e instituciones de gob.ec (descarga controlada).

    Recorre la API por páginas con pausa y agente identificado, descarta contactos y HTML
    largo, y guarda `crudo/gobec/<fecha>/` con su resumen y huellas."""
    import urllib.request
    from datetime import date

    from etl.fuentes.gobec_procedures import (
        fetch_all,
        minimize_institution,
        minimize_procedure,
        write_snapshot,
    )

    folder = config.CRUDO / "gobec" / date.today().isoformat()
    if (folder / "resumen.json").is_file() and not forzar:
        print(json.dumps({"estado": "instantanea_existente", "carpeta": str(folder)}))
        return

    def get(url: str) -> bytes:
        for attempt in range(3):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": GOBEC_AGENT})
                with urllib.request.urlopen(request, timeout=180) as response:  # noqa: S310
                    return response.read()
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(10 * (attempt + 1))
        raise RuntimeError(url)

    procedures, pages = fetch_all("tramites", get, minimize_procedure, delay=pausa)
    institutions, inst_pages = fetch_all("instituciones", get, minimize_institution, delay=pausa)
    summary = write_snapshot(folder, procedures, institutions)
    summary |= {"fecha": folder.name, "paginas": {"tramites": pages, "instituciones": inst_pages},
                "fuente": "https://www.gob.ec/api/v1/", "licencia": "CC-BY (ficha del catálogo "
                "nacional tramites-institucionales-registradoes-en-gob-ec)",
                "minimizacion": "sin campos de contacto ni HTML largo"}  # fmt: skip
    write_json_atomic(folder / "resumen.json", summary, indent=1)
    registered = register_bronze(config.CRUDO / "MANIFEST.csv", [
        {"archivo": f"gobec/{folder.name}/{name}", "ruta": folder / name, "corte": folder.name,
         "url": "https://www.gob.ec/api/v1/", "nota": "gob.ec API; CC BY; instantánea "
         "minimizada (sin contactos)"}
        for name in ("tramites.jsonl.gz", "instituciones.jsonl.gz", "resumen.json")
    ])  # fmt: skip
    print(json.dumps(summary | {"registrados": registered}, ensure_ascii=False))


def digital_government() -> None:
    """Indicadores de gobierno digital desde la última instantánea de gob.ec, comparación con
    la anterior y cruce de GAD municipales con la madurez de ciudades inteligentes (MINTEL)."""
    import statistics

    from etl.fuentes.gobec_procedures import (
        indicators,
        match_cantons,
        read_snapshot,
        snapshot_diff,
    )

    snapshots = sorted(p for p in (config.CRUDO / "gobec").glob("20*") if
                       (p / "resumen.json").is_file())  # fmt: skip
    if not snapshots:
        raise typer.BadParameter("No hay instantáneas; ejecute registrar-gobec")
    current = snapshots[-1]
    procedures = read_snapshot(current, "tramites")
    institutions = read_snapshot(current, "instituciones")
    document = {
        "fuente": "gob.ec, API de trámites e instituciones (MINTEL)",
        "licencia": "CC-BY",
        "instantanea": current.name,
        "instantaneas": [p.name for p in snapshots],
        "unidad": "Trámites registrados por las instituciones en gob.ec",
        **indicators(procedures, institutions),
        "cambios_desde_la_instantanea_anterior": snapshot_diff(
            read_snapshot(snapshots[-2], "tramites"), procedures) if len(snapshots) > 1 else None,
    }  # fmt: skip
    cities_file = config.PLATA / "historico/mintel/nmcis/agregado.json"
    if cities_file.is_file():
        cities = json.loads(cities_file.read_text(encoding="utf-8"))
        latest = max(cities["ediciones"])
        names = {r["codigo_canton"]: r["canton"] for r in sorted(
            cities["internet_cantones"], key=lambda r: r["anio"])}  # fmt: skip
        matched = match_cantons(institutions, names)
        per_canton: dict = defaultdict(list)
        for row in procedures:
            if row["institucion_id"] in matched:
                per_canton[matched[row["institucion_id"]]].append(row)
        rows = [{"codigo_canton": c, "canton": names[c], "tramites": len(v),
                 "con_enlace_en_linea": round(sum(r["enlace_en_linea"] for r in v) / len(v), 4)}
                for c, v in sorted(per_canton.items())]  # fmt: skip
        municipal = sum(1 for i in institutions if i["tipo"] == "Municipal")
        document["gad_municipales"] = {
            "instituciones_municipales": municipal,
            "asociadas_a_un_canton": len(matched),
            "cantones_con_tramites": len(rows),
            "mediana_tramites_por_canton": statistics.median(r["tramites"] for r in rows)
            if rows else None,
            "cantones": rows,
            "nota": "Asociación por el nombre del cantón dentro del nombre del GAD; los no "
            "asociados quedan fuera. Complementa la madurez declarada del MINTEL (edición "
            f"{latest}); no mide la calidad de los trámites.",
        }  # fmt: skip
    document["limites"] = (
        "Mide lo que cada institución registró en gob.ec, no todos los trámites del Estado. "
        "«Con enlace en línea» indica que el trámite enlaza a un servicio digital; «completo en "
        "línea» es la marca de la institución. Sin fecha de creación: la evolución temporal "
        "requiere comparar instantáneas; «modificado» es la última edición del registro."
    )
    target = config.PLATA / "historico/gobierno_digital/tramites.json"
    write_json_atomic(target, document, indent=1)
    print(
        json.dumps(
            {
                "destino": str(target),
                "instantanea": current.name,
                "tramites": document["nacional"]["tramites"],
            },
            ensure_ascii=False,
        )
    )


def openalex_ai() -> None:
    """Instantánea de OpenAlex (CC0) sobre producción científica ecuatoriana en IA y ciencia de
    datos: guarda las respuestas con fecha y URL en Bronce y resume en Plata."""
    import urllib.request
    from datetime import date

    from etl.fuentes.openalex_research import fetch, institution_countries_url, summarize

    def get(url: str) -> bytes:
        for attempt in range(3):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": GOBEC_AGENT})
                with urllib.request.urlopen(request, timeout=90) as response:  # noqa: S310
                    return response.read()
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(5 * (attempt + 1))
        raise RuntimeError(url)

    folder = config.CRUDO / "openalex" / date.today().isoformat()
    snapshot = folder / "respuestas.json"
    if snapshot.is_file():
        responses = json.loads(snapshot.read_text(encoding="utf-8"))
    else:
        responses = fetch(get)
        ids = [g["key"] for g in responses["ia_estricta.instituciones"]["group_by"][:60]]
        responses["paises_de_instituciones"] = json.loads(get(institution_countries_url(ids)))
        write_json_atomic(snapshot, responses, indent=None)
    registered = register_bronze(config.CRUDO / "MANIFEST.csv", [
        {"archivo": f"openalex/{folder.name}/respuestas.json", "ruta": snapshot,
         "corte": folder.name, "url": "https://api.openalex.org/",
         "nota": "OpenAlex, metadatos CC0; respuestas agregadas (sin autores individuales)"}
    ])  # fmt: skip
    countries = {i["id"]: i.get("country_code") for i in
                 responses["paises_de_instituciones"]["results"]}  # fmt: skip
    from etl.fuentes.openalex_research import DEFINITIONS, queries

    document = {
        "fuente": "OpenAlex (OurResearch), índice abierto de producción científica",
        "licencia": "CC0 (metadatos)",
        "consulta": folder.name,
        "consultas": queries(),
        "definiciones": DEFINITIONS,
        **summarize(responses, countries),
        "limites": (
            "Clasificación temática automática de OpenAlex: la IA estricta (subcampo 1702) puede "
            "incluir temas ajenos (por ejemplo, sismología) y la amplia sobreestima. Cuenta "
            "trabajos con al menos un autor de una institución ecuatoriana, sin ponderar por "
            "autoría ni calidad. 2025 puede crecer con la indexación tardía. Mide investigación, "
            "no adopción."
        ),
    }
    target = config.PLATA / "historico/investigacion/openalex_ia.json"
    write_json_atomic(target, document, indent=1)
    print(
        json.dumps(
            {
                "destino": str(target),
                "registrados": registered,
                "ia_estricta": document["ia_estricta_2015_2025"],
            },
            ensure_ascii=False,
        )
    )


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


ACTI_PAGE = (
    "https://www.ecuadorencifras.gob.ec/"
    "encuesta-nacional-de-actividades-de-ciencia-tecnologia-e-innovacion-acti/"
)
ACTI_FILES = (
    "tabulados_acti_2015_csv.zip",
    "tabulados_innovacion_2015_csv.zip",
    "tabulados_ciencia_tecnologia_2015_csv.zip",
    "metodologia_innovacion_2015.pdf",
)


def acti_innovation() -> None:
    """Encuesta ACTI 2012–2014 (INEC–SENESCYT): gasto nacional en ciencia, tecnología e
    innovación y actividades de innovación de las empresas, tal como los tabulados oficiales."""
    from etl.fuentes.acti import __doc__ as method
    from etl.fuentes.acti import read

    folder = config.CRUDO / "inec/acti/2012_2014"
    registered = register_bronze(config.CRUDO / "MANIFEST.csv", [
        {"archivo": f"inec/acti/2012_2014/{name}", "ruta": folder / name, "corte": "2015-12-31",
         "url": ACTI_PAGE, "nota": "INEC-SENESCYT; CC-BY-4.0 (INEC); tabulados oficiales "
         "publicados en 2015 (archivos de 2016); fuera del catálogo nacional; URL = página"}
        for name in ACTI_FILES
    ])  # fmt: skip
    document = {
        "fuente": "INEC y SENESCYT, Encuesta Nacional de Actividades de Ciencia, Tecnología e "
        "Innovación (ACTI) 2012–2014, tabulados oficiales",
        "licencia": "CC-BY-4.0",
        "url": ACTI_PAGE,
        "metodo": method.strip(),
        "poblacion_innovacion": "Empresas con 10 o más personas ocupadas en 14 secciones CIIU "
        "(minas, manufactura, comercio y servicios): marco de 16.826 empresas del DIEE 2014, "
        "muestra de 7.055 y 6.275 efectivas (88,9 %); resultados expandidos. Manual de Oslo "
        "2006.",
        "periodo": "2012–2014 (única ronda con tabulados abiertos)",
        "tablas": read(folder),
        "limites": [
            "Una sola ronda, hace más de diez años: es una línea base, no una tendencia.",
            "En las tablas por sector y tamaño cada celda es un porcentaje del total de empresas "
            "investigadas (las filas suman el total), no una tasa dentro del sector.",
            "Las empresas con menos de 10 personas ocupadas no están en la población.",
        ],
    }
    target = config.PLATA / "historico/inec/acti/2012_2014.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "registrados": registered,
                      "tablas": sum(len(t) for t in document["tablas"].values())},
                     ensure_ascii=False))  # fmt: skip


SENAE_PACKAGE = "https://www.datosabiertos.gob.ec/api/3/action/package_show?id="
SENAE_REGIMES = {  # régimen → (ficha CKAN, sufijo de salida)
    "general": ("datos-de-declaraciones-aduaneras-de-importacion-regimen-general", ""),
    "simplificado": ("datos-de-declaraciones-aduaneras-de-importacion-regimen-simplificado",
                     "_simplificado"),
}  # fmt: skip


def senae_imports(
    regimen: Annotated[str, typer.Option(help="general o simplificado (courier)")] = "general",
    limite: Annotated[int, typer.Option(min=0, help="Recursos a procesar (0 = todos)")] = 0,
) -> None:
    """Importaciones aduaneras del SENAE (CC BY) procesadas en flujo, sin guardar los CSV:
    agregados por mes, capítulo, bienes TIC y país de origen, con recibo por recurso."""
    import urllib.request
    from collections import defaultdict

    from etl.fuentes.senae_imports import ICT_GOODS, process_resource

    if regimen not in SENAE_REGIMES:
        raise typer.BadParameter("regimen debe ser general o simplificado")
    paquete, suffix = SENAE_REGIMES[regimen]
    request = urllib.request.Request(SENAE_PACKAGE + paquete,
                                     headers={"User-Agent": "ObservatorioEPN-Bot/0.1"})  # fmt: skip
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        package = json.load(response)["result"]
    write_json_atomic(config.CRUDO / f"senae/ficha_importaciones{suffix}.json", package, indent=1)
    resources = [r for r in package["resources"] if r["url"].lower().endswith(".csv")]
    resources.sort(key=lambda r: r["url"])
    parts = config.PLATA / f"historico/senae/partes{suffix}"

    def with_retries(resource):
        # Un corte de red en un archivo de 200–450 MB no detiene la corrida: hasta 3 intentos.
        for attempt in range(3):
            try:
                return process_resource(resource, parts, simplified=regimen == "simplificado")
            except (TimeoutError, OSError):
                if attempt == 2:
                    raise
                time.sleep(30 * (attempt + 1))
        return None

    results = [with_retries(r) for r in resources[: limite or None]]
    months: dict = defaultdict(lambda: {"lineas": 0, "fob": 0.0, "cif": 0.0})
    ict_year: dict = defaultdict(lambda: {"lineas": 0, "fob": 0.0, "cif": 0.0})
    countries: dict = defaultdict(float)
    chapters: dict = defaultdict(float)
    ict_months = []
    for result in results:
        for month, value in result["por_mes"].items():
            for key in ("lineas", "fob", "cif"):
                months[month][key] += value[key]
        for row in result["tic_por_mes"]:
            ict_months.append(row)
            entry = ict_year[(row["mes"][:4], row["categoria"])]
            for key in ("lineas", "fob", "cif"):
                entry[key] += row[key]
        for row in result["tic_por_pais"]:
            countries[(row["anio"], row["pais"])] += row["fob"]
        for row in result["por_capitulo"]:
            chapters[(row["anio"], row["capitulo"])] += row["fob"]
    years = sorted({m[:4] for m in months})
    # Picos aislados por capítulo y archivo: el promedio mensual del capítulo en un archivo supera
    # 2,5 veces el de los archivos vecinos y pesa más del 10 % del archivo. Distingue un probable
    # error de registro de un crecimiento sostenido. No se corrige; se señala porque infla el total.
    periods = []
    for result in sorted(results, key=lambda r: min(r["por_mes"]) if r["por_mes"] else ""):
        if not result["por_mes"]:
            continue
        months_in = len(result["por_mes"])
        total = sum(v["fob"] for v in result["por_mes"].values())
        by_chapter: dict = defaultdict(float)
        for row in result["por_capitulo"]:
            by_chapter[row["capitulo"]] += row["fob"]
        periods.append((min(result["por_mes"]), max(result["por_mes"]), months_in, total,
                        by_chapter))  # fmt: skip
    anomalies = []
    for i, (first, last, n, total, by_chapter) in enumerate(periods):
        for chapter, value in by_chapter.items():
            neighbors = [
                p[4].get(chapter, 0.0) / p[2] for p in (periods[i - 1 : i] + periods[i + 1 : i + 2])
            ]
            share = value / total if total else 0
            if neighbors and value / n > 2.5 * max(neighbors) and share > 0.10:
                anomalies.append({"periodo": f"{first}/{last}", "capitulo": chapter,
                                  "fob_usd": round(value, 2),
                                  "promedio_mensual_vecino_usd": round(max(neighbors), 2),
                                  "participacion_en_el_periodo": round(share, 4)})  # fmt: skip
    annual = []
    for year in years:
        total = sum(v["fob"] for m, v in months.items() if m.startswith(year))
        ict = sum(v["fob"] for (y, _), v in ict_year.items() if y == year)
        annual.append({"anio": int(year), "meses": sum(m.startswith(year) for m in months),
                       "lineas": sum(v["lineas"] for m, v in months.items() if m.startswith(year)),
                       "fob_total_usd": round(total, 2), "fob_tic_usd": round(ict, 2),
                       "participacion_tic": round(ict / total, 4) if total else None})  # fmt: skip
    top = {}
    for year in years:
        ranked = sorted(((p, v) for (y, p), v in countries.items() if y == year),
                        key=lambda x: -x[1])[:10]  # fmt: skip
        top[year] = [{"pais": p, "fob_tic_usd": round(v, 2)} for p, v in ranked]
    document = {
        "fuente": f"SENAE, registros de importaciones aduaneras, régimen {regimen} "
        "(datos abiertos)",
        "regimen": regimen,
        "licencia": package.get("license_id"), "ficha": f"https://www.datosabiertos.gob.ec/dataset/{paquete}",
        "unidad": "Dólares FOB y CIF declarados; líneas de declaración",
        "bienes_tic": {"definicion": "Aproximación por partidas a la lista de bienes TIC de la "
                       "OCDE (HS 2017)", "partidas": ICT_GOODS},
        "anual": annual,
        "tic_por_anio_y_categoria": [{"anio": int(y), "categoria": c, **{k: round(v, 2) for k, v
                                      in val.items()}} for (y, c), val in sorted(ict_year.items())],
        "tic_por_mes": sorted(ict_months, key=lambda r: (r["mes"], r["categoria"])),
        "principales_origenes_tic": top,
        "capitulos_por_anio": [{"anio": int(y), "capitulo": c, "fob_usd": round(v, 2)}
                               for (y, c), v in sorted(chapters.items())],
        "alcance": "Líneas con salida autorizada" + ("" if regimen == "simplificado" else
                   " e importación a consumo (régimen 10)") + ", comparables con las estadísticas "
                   "oficiales; el desglose por régimen y estado incluye todas las líneas.",
        "por_regimen_y_estado": [row for r in results for row in r["por_regimen_y_estado"]],
        "anomalias_de_fuente": anomalies,
        "recibos": [r["recibo"] | {"filas_validas": r["filas_validas"],
                                   "filas_comparables": r["filas_comparables"],
                                   "filas_invalidas": r["filas_invalidas"]} for r in results],
        "limites": [
            "Los registros no identifican al importador: no se vinculan con las empresas.",
            "Los CSV no se guardan; la integridad se respalda con el SHA-256 calculado en flujo.",
            "La categoría TIC es una aproximación por partidas; incluye bienes de consumo.",
            "El año en curso es parcial.",
            *[f"{a['periodo']}: el capítulo {a['capitulo']} suma {a['fob_usd'] / 1e9:.2f} mil M "
              "USD, más de 2,5 veces el promedio mensual de los periodos vecinos; probable error "
              "de registro en la fuente que infla el total (no se corrige)." for a in anomalies],
        ],
    }  # fmt: skip
    target = config.PLATA / f"historico/senae/importaciones{suffix}.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "recursos": len(results),
                      "lineas": sum(r["filas_validas"] for r in results),
                      "invalidas": sum(r["filas_invalidas"] for r in results),
                      "bytes_leidos": sum(r["recibo"]["bytes"] for r in results)},
                     ensure_ascii=False))  # fmt: skip


SENESCYT_OFFER = (
    "https://www.datosabiertos.gob.ec/dataset/b2c4bf96-7c3b-40d5-8f8c-3a7a929bdb4b/resource/"
    "5a244b71-e3aa-4ee1-9e40-6bb03c5dfe68/download/base-datos-abiertos_oferta-academica_05022025.xlsx"
)
TIC_SUBAREAS = {
    "inteligencia_artificial": r"inteligencia artificial|machine learning|aprendizaje autom",
    "ciencia_de_datos": r"ciencia de datos|datos|analitica|big data|estadistica computacional",
    "ciberseguridad": r"ciberseguridad|seguridad (informatica|de la informacion)",
    "software": r"software|programacion|desarrollo (de )?(aplicaciones|web)",
    "redes_y_telecomunicaciones": r"redes|telecomunicaciones|telematica",
    "sistemas_e_informatica": r"sistemas|informatica|computacion|tecnologias de la informacion",
}


def senescyt_academic_offer() -> None:
    """Oferta académica de las IES (SENESCYT, CC BY-NC): carreras del campo TIC (CINE-F 06)
    vigentes por nivel, modalidad, provincia y financiamiento, con subáreas por nombre. Licencia
    no comercial: se procesa y muestra con atribución, pero no entra al catálogo abierto."""
    import re
    from collections import defaultdict

    from python_calamine import CalamineWorkbook

    from etl.common import normalizar

    folder = config.CRUDO / "senescyt/oferta"
    path = folder / "base-datos-abiertos_oferta-academica_05022025.xlsx"
    register_bronze(config.CRUDO / "MANIFEST.csv", [{
        "archivo": f"senescyt/oferta/{path.name}", "ruta": path, "corte": "2025-02-05",
        "url": SENESCYT_OFFER, "nota": "SENESCYT; CC-BY-NC (ficha del catálogo nacional): uso no "
        "comercial con atribución, sin redistribución abierta"}])  # fmt: skip
    rows = list(CalamineWorkbook.from_path(str(path)).get_sheet_by_index(0).iter_rows())
    start = next(i for i, r in enumerate(rows) if r and r[0] == "NOMBRE_IES")
    header = rows[start]
    if header[:10] != ["NOMBRE_IES", "TIPO_IES", "TIPO_FINANCIAMIENTO", "NOMBRE_CARRERA",
                       "CAMPO_AMPLIO", "NIVEL_FORMACIÓN", "MODALIDAD", "PROVINCIA", "CANTÓN",
                       "ESTADO"]:  # fmt: skip
        raise ValueError("Encabezado inesperado en la oferta académica")
    programs = [dict(zip(header, r, strict=False)) for r in rows[start + 1 :] if r and r[0]]
    current = [p for p in programs if normalizar(p["ESTADO"]).startswith("VIGENTE")]

    def is_tic(p):
        return normalizar(p["CAMPO_AMPLIO"]).startswith("TECNOLOGIAS DE LA INFORMACION")

    def level(p):
        text = normalizar(p["NIVEL_FORMACIÓN"])
        return ("posgrado" if "POSGRADO" in text or "CUARTO" in text else
                "tecnico_tecnologico" if "TECN" in text else "grado")  # fmt: skip

    tic = [p for p in current if is_tic(p)]
    groups: dict = defaultdict(lambda: defaultdict(int))
    for p in tic:
        groups["por_nivel"][level(p)] += 1
        groups["por_modalidad"][p["MODALIDAD"]] += 1
        groups["por_provincia"][p["PROVINCIA"]] += 1
        groups["por_financiamiento"][p["TIPO_FINANCIAMIENTO"]] += 1
        groups["por_tipo_ies"][p["TIPO_IES"]] += 1
        name = normalizar(p["NOMBRE_CARRERA"]).lower()
        for area, pattern in TIC_SUBAREAS.items():
            if re.search(pattern, name):
                groups["por_subarea"][area] += 1
    by_field: dict = defaultdict(int)
    for p in current:
        by_field["TIC" if is_tic(p) else "Otros campos"] += 1
    document = {
        "fuente": "SENESCYT, base de datos de oferta académica de las IES (catálogo nacional)",
        "licencia": "CC-BY-NC", "uso": "No comercial con atribución; no se redistribuye como "
        "dato abierto", "corte": "2025-02-05", "url": SENESCYT_OFFER,
        "carreras_registradas": len(programs), "carreras_vigentes": len(current),
        "carreras_tic_vigentes": len(tic),
        "participacion_tic": round(len(tic) / len(current), 4) if current else None,
        **{k: dict(sorted(v.items(), key=lambda x: -x[1])) for k, v in groups.items()},
        "ies_con_mas_carreras_tic": [
            {"ies": ies, "carreras": n} for ies, n in sorted(
                ((i, sum(1 for p in tic if p["NOMBRE_IES"] == i))
                 for i in {p["NOMBRE_IES"] for p in tic}), key=lambda x: -x[1])[:15]],
        "limites": [
            "Oferta (carreras habilitadas), no matrícula ni graduados: SENESCYT publica títulos "
            "y matrícula con licencia no comercial o sin campo TIC homologado.",
            "Las subáreas se asignan por el nombre de la carrera; una carrera puede tener varias.",
            "Campo TIC según la Clasificación Internacional Normalizada de la Educación (CINE-F "
            "2013, campo 06) declarada por la IES.",
        ],
    }  # fmt: skip
    target = config.PLATA / "historico/senescyt/oferta_tic.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "carreras_vigentes": len(current),
                      "carreras_tic_vigentes": len(tic)}, ensure_ascii=False))  # fmt: skip


def register(app: typer.Typer) -> None:
    app.command("enesem-tic")(enesem_tic)
    app.command("enemdu-tic")(enemdu_tic)
    app.command("sercop-nacional")(sercop_national)
    app.command("sercop-tecnologia")(sercop_technology)
    app.command("registrar-gobec")(register_gobec)
    app.command("openalex-ia")(openalex_ai)
    app.command("gobierno-digital")(digital_government)
    app.command("mintel-enhd")(mintel_digital_skills)
    app.command("mintel-nmcis")(mintel_smart_cities)
    app.command("sri-economia-digital")(sri_digital_economy)
    app.command("senadi-patentes")(senadi_patents)
    app.command("acti-innovacion")(acti_innovation)
    app.command("senae-importaciones")(senae_imports)
    app.command("senescyt-oferta")(senescyt_academic_offer)
