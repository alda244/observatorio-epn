"""Entrada única del ETL.

Un solo flujo: fuentes (SCVS/INEC/BCE) -> procesamiento (cohorte, Gold) ->
persistencia (PostgreSQL) -> publicación. Vive completo en `etl historico`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from etl import config
from etl.commands.company_profiles import register as register_profile_commands
from etl.commands.gold import register as register_gold_commands
from etl.commands.monitoring import register as register_monitoring_commands
from etl.commands.sri_sales import register as register_sri_sales_commands
from etl.common import configurar_registro, register_bronze, write_json_atomic
from etl.fuentes.enesem import process_survey
from etl.fuentes.enesem_tic import process_tic
from etl.fuentes.regulatory import build_context
from etl.publicacion.ckan import prepare_catalog

app = typer.Typer(
    add_completion=False,
    help="ETL del Componente B: fuentes SCVS/INEC/BCE, cohorte histórica y Gold.",
)
historico_app = typer.Typer(
    add_completion=False,
    help=(
        "Fuentes 2012-2025 (SCVS, REEM, BCE), cohorte, Gold y preparación relacional. "
        "Los comandos de auditoría/planificación no regeneran los datasets."
    ),
)
register_gold_commands(historico_app)
register_monitoring_commands(historico_app)
register_sri_sales_commands(historico_app)
register_profile_commands(historico_app)
historico_app.command("enesem")(process_survey)


@historico_app.command("publicar-catalogo")
def publish_catalog(
    aplicar: bool = typer.Option(False, help="Escribe en CKAN; por defecto solo simula"),
) -> None:
    """Sincroniza los paquetes preparados con CKAN (CKAN_API_URL y CKAN_API_KEY en .env)."""
    import os

    from dotenv import dotenv_values

    from etl.publicacion.ckan import ckan_action_client, dry_run_client, sync_packages

    settings = {**dotenv_values(config.RAIZ / ".env"), **os.environ}
    prepared = sorted((config.DATOS / "seleccion/ckan").glob("*.json"))
    if not prepared:
        raise typer.BadParameter("No hay paquetes preparados; ejecute prepare_catalog")
    packages = json.loads(prepared[-1].read_text(encoding="utf-8"))
    log: list = []
    if aplicar:
        if not settings.get("CKAN_API_URL") or not settings.get("CKAN_API_KEY"):
            raise typer.BadParameter("Faltan CKAN_API_URL o CKAN_API_KEY")
        action = ckan_action_client(settings["CKAN_API_URL"], settings["CKAN_API_KEY"])
    else:
        action = dry_run_client(log)
    summary = sync_packages(packages, action)
    print(json.dumps({"modo": "aplicado" if aplicar else "simulacion", "paquetes": len(packages),
                      **summary, "acciones": log[:40]}, ensure_ascii=False, indent=2))  # fmt: skip


@historico_app.command("verificar-publicacion")
def verify_open_data_publication(
    base_url: Annotated[str, typer.Option(help="URL base donde se sirven los conjuntos")],
    dcat: Annotated[bool, typer.Option(help="Escribe catalogo.dcat.jsonld con esa URL")] = False,
) -> None:
    """Descarga cada recurso preparado desde `base_url` y compara su SHA-256 con los metadatos.

    Solo una URL HTTPS no local cuenta como publicación; con una URL local verifica el servicio
    sin declarar cumplimiento. Solo lectura sobre el servidor."""
    import urllib.error
    import urllib.request

    from etl.publicacion.open_data import dcat_catalog, verify_publication

    target = config.DATOS / "publicacion/abiertos"

    def get(url: str) -> tuple[int, bytes]:
        try:
            with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310 (URL del usuario)
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, b""
        except urllib.error.URLError:
            return 0, b""

    result = verify_publication(target, base_url, get)
    if dcat:
        write_json_atomic(target / "catalogo.dcat.jsonld", dcat_catalog(target, base_url), 1)
    print(json.dumps(result, ensure_ascii=False, indent=1))


@historico_app.command("validar-catalogo")
def validate_catalog() -> None:
    """Valida los paquetes CKAN preparados contra el contrato de metadatos (solo lectura)."""
    from etl.publicacion.ckan import is_public, validate_package

    prepared = sorted((config.DATOS / "seleccion/ckan").glob("*.json"))
    if not prepared:
        raise typer.BadParameter("No hay paquetes preparados; ejecute preparar-ckan")
    packages = json.loads(prepared[-1].read_text(encoding="utf-8"))
    problems = {p["name"]: issues for p in packages if (issues := validate_package(p))}
    print(json.dumps({
        "archivo": prepared[-1].name,
        "paquetes": len(packages),
        "validos": len(packages) - len(problems),
        "publicables_por_licencia": sum(
            1 for p in packages
            if {e["key"]: e["value"] for e in p["extras"]}.get("publicable") == "true"
        ),
        "publicos_tras_regla_de_recursos": sum(1 for p in packages if is_public(p)),
        "problemas": problems,
    }, ensure_ascii=False, indent=2))  # fmt: skip
    if problems:
        raise typer.Exit(code=1)


@historico_app.command("enesem-tic")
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


@historico_app.command("preparar-datos-abiertos")
def prepare_open_data(destino: Path | None = None) -> None:
    """Prepara en local CSV, metadatos y validación de los conjuntos con licencia abierta.

    Solo lectura sobre la base (Gold activo) y los artefactos INEC; no publica nada."""
    from sqlalchemy import create_engine, text

    from etl.publicacion.open_data import prepare

    destino = destino or config.DATOS / "publicacion/abiertos"
    inec = config.DATOS / "plata/historico/inec"
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})

    def gold(view: str, columns: list[str]):
        def load():
            with engine.connect() as connection:
                connection.execute(text("SET TRANSACTION READ ONLY"))
                release = connection.execute(
                    text("SELECT release_key, release_id FROM public.v_gold_release WHERE active")
                ).one()
                rows = connection.execute(
                    text(
                        f"SELECT {', '.join(columns)} FROM public.{view} "
                        "WHERE release_key = :r ORDER BY artifact_row"
                    ),
                    {"r": release[0]},
                ).all()
                total = connection.execute(
                    text(f"SELECT count(*) FROM public.{view} WHERE release_key = :r"),
                    {"r": release[0]},
                ).scalar()
            source = {"procedencia": f"Gold {release[1]} ({view})", "filas_fuente": total}
            return columns, [list(r) for r in rows], source

        return load

    def from_json(name: str, fields: list[str]):
        def load():
            document = json.loads((inec / name).read_text(encoding="utf-8"))
            rows = [[r.get(f) for f in fields] for r in document["registros"]]
            sha = document.get("sha256") or [e["sha256"] for e in document.get("ediciones", [])]
            source = {"procedencia": {"artefacto": name, "sha256_origen": sha},
                      "filas_fuente": len(document["registros"])}  # fmt: skip
            return fields, rows, source

        return load

    def tomo1():
        document = json.loads((inec / "enesem/2024.json").read_text(encoding="utf-8"))
        rows = [
            [section, data["descripcion"], indicator, v["oficial"], v["estimacion"],
             v["diferencia_absoluta"]]
            for section, data in document["datos"].items()
            for indicator, v in data["indicadores"].items()
        ]  # fmt: skip
        columns = ["seccion_ciiu", "descripcion", "indicador", "valor_oficial",
                   "estimacion_microdatos", "diferencia_absoluta"]  # fmt: skip
        origin = {"cuadro": document["cuadro"], "sha256_origen": document["sha256"]}
        source = {"procedencia": origin, "filas_fuente": len(rows)}
        return columns, rows, source

    def sri_sales():
        import polars as pl

        from etl.commands.sri_sales import CATALOG_LICENSES
        from etl.fuentes.sri_ventas import MEASURES

        folder = config.PLATA / "historico/sri/ventas"
        index = json.loads((folder / "serie.json").read_text(encoding="utf-8"))
        columns = ["anio", "mes", "provincia", "canton", "sector", *MEASURES]
        resources = []
        for year in sorted(int(y) for y in index["archivos"]):
            if not CATALOG_LICENSES.get(year):
                continue  # 2021: la ficha no declara licencia
            frame = pl.read_parquet(folder / f"{year}.parquet", columns=columns)
            rows = [["" if v is None else str(v) for v in r] for r in frame.iter_rows()]
            resources.append({
                "archivo": f"sri_ventas_{year}.csv", "columnas": columns, "filas": rows,
                "filas_fuente": frame.height, "periodo": str(year),
                "corte": f"{year}-{max(r[1] for r in frame.iter_rows()):02d}",
                "licencia": "CC-BY (ficha " + f"ventas_compras-{year})",
                "origen_sha256": index["archivos"][str(year)],
            })  # fmt: skip
        dictionary = [
            ["anio, mes", "Año y mes fiscal de la declaración (SRI)"],
            ["provincia, canton", "Lugar de recaudación del tributo (SRI); ND sin documentar"],
            ["sector", "Sección CIIU 4.0 nivel 1; vacío = sin sector; 9, V, W, X sin documentar"],
            ["total_ventas", "TOTAL_VENTAS del SRI: «todas las operaciones gravadas»"],
            ["exportaciones", "EXPORTACIONES: bienes y servicios"],
            ["ventas_netas_tarifa_gravada", "Tarifa distinta de cero (TARIFA_12 hasta 2024); "
             "en 2025 incluye tarifa variable y 5 %, en 2026 no"],
            ["ventas_netas_tarifa_0", "Tarifa 0 %"],
            ["ventas_netas_tarifa_variable, ventas_netas_tarifa_5",
             "Desde 2025; vacío antes (no publicado)"],
            ["compras_* , importaciones, total_compras", "Compras declaradas e importaciones"],
        ]  # fmt: skip
        return {
            "recursos": resources, "diccionario": dictionary,
            "metodologia": "Lectura validada contra el diccionario DD-04-2021-V01 o "
            "DD-17-2025-V01; importes exactos en USD con punto decimal; vacíos sin rellenar. "
            "No se publica una cifra de ventas locales: su definición no está documentada.",
            "procedencia": {"pagina": "https://www.sri.gob.ec/datasets", "huella": index["huella"]},
            "exclusiones": "2021: la ficha ventas_compras-2021 no declara licencia.",
        }  # fmt: skip

    def sercop_national():
        document = json.loads(
            (config.PLATA / "historico/sercop/nacional/agregado.json").read_text(encoding="utf-8")
        )
        columns = list(document["paquetes"][0]["filas"][0])
        rows = [[r[c] for c in columns] for p in document["paquetes"] for r in p["filas"]]
        hashes = {p["archivo"]: p["sha256"] for p in document["paquetes"]}
        return {
            "recursos": [{"archivo": "sercop_contratacion_nacional.csv", "columnas": columns,
                          "filas": rows, "filas_fuente": len(rows), "periodo": "2015–2026",
                          "licencia": "CC-BY-3.0-EC",
                          "origen_sha256": hashes}],
            "diccionario": [
                ["procesos", "Procesos (ocid) del paquete anual, última versión"],
                ["adjudicaciones, monto_adjudicado_usd", "Adjudicaciones; valor corregido en USD"],
                ["adjudicaciones_multiproveedor", "Adjudicaciones con más de un proveedor"],
                ["proveedores", "Proveedores distintos (RUC OCDS) en la fila"],
                ["contratos, monto_contratado_usd", "Contratos y monto publicado en USD"],
                ["contratos_atipicos, monto_contratado_atipico_usd",
                 document["regla_atipicos"]],
            ],
            "metodologia": "Paquetes OCDS tabulares del SERCOP; versión más reciente por proceso; "
            "montos solo en USD; año del paquete.",
            "procedencia": {p["archivo"]: p["publicado_sercop"] for p in document["paquetes"]},
        }  # fmt: skip

    def mintel_skills():
        document = json.loads(
            (config.PLATA / "historico/mintel/enhd/2021.json").read_text(encoding="utf-8")
        )
        columns = ["tipo_encuestado", "indicador", "respuestas_validas", "si", "proporcion"]
        rows = [
            ["Total", k, v["respuestas_validas"], v["si"], v["proporcion"]]
            for k, v in document["total"].items()
        ]
        rows += [
            [group, k, v["respuestas_validas"], v["si"], v["proporcion"]]
            for group, values in document["por_tipo"].items()
            for k, v in values.items()
        ]
        return {
            "recursos": [{"archivo": "mintel_habilidades_digitales_2021.csv", "columnas": columns,
                          "filas": rows, "filas_fuente": len(rows), "periodo": "2021",
                          "licencia": "CC-BY-4.0", "origen_sha256": document["sha256"]}],
            "diccionario": [[k, v] for k, v in document["indicadores"].items()],
            "metodologia": document["poblacion"] + ". " + document["limites"],
            "procedencia": {"ficha": document["ficha"], "archivo": document["archivo"]},
        }  # fmt: skip

    def household_tic():
        document = json.loads((inec / "enemdu_tic/serie.json").read_text(encoding="utf-8"))
        columns = ["anio", "indicador", "unidad", "dominio", "categoria", "valor",
                   "error_estandar", "cv", "ic95_inferior", "ic95_superior", "n_muestra",
                   "numerador_expandido", "denominador_expandido", "precision"]  # fmt: skip
        rows = [
            [year, indicator, document["unidades"][indicator]["unidad"], domain, category,
             e["valor"], e["error_estandar"], e["cv"], e["ic95"][0], e["ic95"][1],
             e["n_muestra"], e["numerador_expandido"], e["denominador_expandido"], e["precision"]]
            for year, edition in document["ediciones"].items()
            for indicator, domains in edition["indicadores"].items()
            for domain, categories in domains.items()
            for category, e in categories.items() if e
        ]  # fmt: skip
        origins = {y: e["sha256"] for y, e in document["ediciones"].items()}
        return {
            "recursos": [{"archivo": "enemdu_tic_2022_2025.csv", "columnas": columns, "filas": rows,
                          "filas_fuente": len(rows), "periodo": "2022–2025",
                          "licencia": "CC-BY-4.0",
                          "origen_sha256": origins}],
            "diccionario": [[k, f"{v['indicador']} ({v['unidad']})"]
                            for k, v in document["unidades"].items()],
            "metodologia": document["metodo"] + " " + document["limites"],
            "procedencia": {"pagina": document["pagina"],
                            "validacion": document["validacion_porcentajes_oficiales"]},
        }  # fmt: skip

    def smart_cities():
        document = json.loads(
            (config.PLATA / "historico/mintel/nmcis/agregado.json").read_text(encoding="utf-8")
        )
        editions = document["ediciones"]
        origins = {y: e["sha256"] for y, e in editions.items()}
        questions = ["anio", "codigo", "nivel", "dimension", "pregunta", "gad_si", "gad_no",
                     "gad_sin_respuesta", "proporcion_si"]  # fmt: skip
        provinces = ["anio", "provincia", "gad", "gad_con_respuesta", "si", "no", "proporcion_si"]
        internet = ["anio", "codigo_canton", "provincia", "canton", "hogares_internet"]
        resource = {"licencia": "CC-BY-4.0", "origen_sha256": origins}
        return {
            "recursos": [
                {"archivo": "nmcis_preguntas.csv", "columnas": questions, "periodo": "2020–2025",
                 "filas": [[int(y), *[q[c] for c in questions[1:]]]
                           for y, e in editions.items() for q in e["por_pregunta"]],
                 "filas_fuente": sum(len(e["por_pregunta"]) for e in editions.values()),
                 **resource},
                {"archivo": "nmcis_provincias.csv", "columnas": provinces, "periodo": "2020–2025",
                 "filas": [[int(y), name, *[v[c] for c in provinces[2:]]]
                           for y, e in editions.items() for name, v in e["por_provincia"].items()],
                 "filas_fuente": sum(len(e["por_provincia"]) for e in editions.values()),
                 **resource},
                {"archivo": "nmcis_internet_cantones.csv", "columnas": internet,
                 "periodo": "2022–2025",
                 "filas": [[r[c] for c in internet] for r in document["internet_cantones"]],
                 "filas_fuente": len(document["internet_cantones"]), **resource},
            ],
            "diccionario": [
                ["codigo, nivel, dimension", "Código UIT-T Y.4904; nivel 1–5 y dimensión según la "
                 "letra (E, I, D, S, V)"],
                ["gad_si, gad_no, gad_sin_respuesta", "GAD municipales por respuesta declarada"],
                ["proporcion_si", "gad_si / (gad_si + gad_no); vacío si nadie responde"],
                ["hogares_internet", document["indicador_internet"]],
            ],
            "metodologia": document["metodologia"] + " " + document["limites"],
            "procedencia": {"ficha": document["ficha"], "rupturas": document["rupturas_internet"],
                            "contraste_enemdu": document["contraste_enemdu"]},
            "exclusiones": "Porcentaje cantonal de hogares con internet de 2020: "
            + editions["2020"]["internet_hogares"].get("excluido", ""),
        }  # fmt: skip

    def digital_registries():
        document = json.loads(
            (config.PLATA / "historico/sri/economia_digital/catastros.json").read_text(
                encoding="utf-8"
            )
        )
        providers = document["prestadores_servicios_digitales"]
        categories = ["categoria", "entradas", "prestadores"]
        designations = ["tipo", "anio_inicio", "sociedades"]
        kinds = {"mercados_en_linea": "Mercado en línea",
                 "agregadores_de_pago": "Agregador de pago"}  # fmt: skip
        rows = [[label, year, count] for key, label in kinds.items()
                for year, count in document[key]["por_anio_de_inicio"].items()]  # fmt: skip
        return {
            "recursos": [
                {"archivo": "sri_prestadores_digitales_por_categoria.csv", "columnas": categories,
                 "filas": [[c[k] for k in categories] for c in providers["por_categoria"]],
                 "filas_fuente": len(providers["por_categoria"]), "periodo": "corte 2026-12",
                 "licencia": "CC-BY-4.0", "origen_sha256": providers["sha256"]},
                {"archivo": "sri_calificaciones_economia_digital.csv", "columnas": designations,
                 "filas": rows, "filas_fuente": len(rows), "periodo": "2022–2026",
                 "licencia": "CC-BY-4.0",
                 "origen_sha256": {document[k]["archivo"]: document[k]["sha256"] for k in kinds}},
            ],
            "diccionario": [
                ["categoria", "Clasificación propia por palabras clave de la descripción del SRI"],
                ["entradas", "Filas del catastro (un prestador puede tener varias grafías)"],
                ["prestadores", "Nombres distintos tras normalizar mayúsculas y signos"],
                ["tipo, anio_inicio, sociedades", "Sociedades calificadas por año de inicio"],
            ],
            "metodologia": document["clasificacion"]["metodo"] + " " + document["limites"],
            "procedencia": {"reglas": document["clasificacion"]["reglas"]},
        }  # fmt: skip

    def industrial_property():
        document = json.loads(
            (config.PLATA / "historico/senadi/patentes/agregado.json").read_text(encoding="utf-8")
        )
        columns = ["anio", "residencia", "modalidad", "solicitudes", "anio_completo"]
        sectors = ["anio", "sector", "solicitudes"]
        rows, by_sector = [], []
        for year, data in document["anios"].items():
            for modality, total in data["por_modalidad"].items():
                residents = data["residentes_por_modalidad"].get(modality, 0)
                rows.append([int(year), "Ecuador", modality, residents, data["completo"]])
                rows.append([int(year), "Exterior", modality, total - residents, data["completo"]])
            by_sector += [[int(year), name, n] for name, n in data["por_sector"].items()]
        resource = {"licencia": "CC-BY-4.0", "origen_sha256": document["sha256"],
                    "periodo": "2011–2021 (2021 hasta septiembre)"}  # fmt: skip
        return {
            "recursos": [
                {"archivo": "senadi_solicitudes_por_modalidad.csv", "columnas": columns,
                 "filas": rows, "filas_fuente": len(rows), **resource},
                {"archivo": "senadi_solicitudes_por_sector.csv", "columnas": sectors,
                 "filas": by_sector, "filas_fuente": len(by_sector), **resource},
            ],
            "diccionario": [
                ["residencia", "País de origen del titular: Ecuador o exterior"],
                ["modalidad", "Tipo de solicitud de propiedad industrial"],
                ["sector", "Sector tecnológico normalizado (variantes de escritura unificadas)"],
                ["anio_completo", "Falso en 2021 (enero a septiembre)"],
            ],
            "metodologia": document["unidad"] + ". " + document["limites"],
            "procedencia": {"ficha": document["ficha"], "archivo": document["archivo"]},
        }  # fmt: skip

    loaders = {
        "senadi-solicitudes-propiedad-industrial": industrial_property,
        "mintel-ciudades-inteligentes": smart_cities,
        "sri-catastros-economia-digital": digital_registries,
        "inec-enemdu-tic-hogares-personas": household_tic,
        "sri-ventas-compras-formulario-104": sri_sales,
        "sercop-contratacion-nacional": sercop_national,
        "mintel-habilidades-digitales-2021": mintel_skills,
        "inec-reem-estadisticas": gold(
            "v_gold_reem_estadistica",
            [
                "anio",
                "territorio",
                "actividad",
                "population",
                "aggregation_level",
                "source_rows",
                "variable",
                "unit",
                "value_repr",
                "nonmissing",
                "missing",
                "invalid",
                "precision_basis",
                "edition_product",
            ],
        ),  # fmt: skip
        "inec-reem-tabulados": gold(
            "v_gold_reem_tabulados_oficiales",
            [
                "cuadro",
                "categoria",
                "serie",
                "valor",
                "valor_crudo",
                "es_porcentaje",
                "definition",
                "population",
                "unit",
                "unit_verified",
                "statistical_eligible",
            ],
        ),  # fmt: skip
        "inec-enesem-tomo1-2024": tomo1,
        "inec-enesem-tic-cuadros-2024": from_json(
            "enesem_tic/2024.json",
            [
                "cuadro",
                "titulo",
                "dimension",
                "codigo",
                "categoria",
                "indicador",
                "unidad",
                "valor",
            ],
        ),
        "inec-enesem-tic-serie-2016-2024": from_json(
            "enesem_tic/serie.json",
            [
                "anio",
                "concepto",
                "indicador",
                "dimension",
                "categoria",
                "valor",
                "empresas_expandidas",
                "observaciones",
                "esquema",
            ],
        ),  # fmt: skip
    }
    try:
        summary = prepare(loaders, destino)
    finally:
        engine.dispose()
    print(json.dumps(summary, ensure_ascii=False, indent=2))


ENEMDU_TIC_BASE = (
    "https://www.ecuadorencifras.gob.ec/documentos/web-inec/Estadisticas_Sociales/TIC/"
)


@historico_app.command("enemdu-tic")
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


@historico_app.command("sercop-nacional")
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


@historico_app.command("mintel-enhd")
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


@historico_app.command("mintel-nmcis")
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


@historico_app.command("sri-economia-digital")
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


@historico_app.command("senadi-patentes")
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


@historico_app.command("proyectar-tic")
def project_tic() -> None:
    """Proyección exploratoria de la serie TIC armonizada (ingenuo frente a lineal)."""
    print(json.dumps(_project_tic(), ensure_ascii=False, indent=2))


historico_app.command("contexto-regulatorio")(build_context)
historico_app.command("preparar-ckan")(prepare_catalog)
app.add_typer(historico_app, name="historico")

OpcionDetalle = typer.Option(False, "--detallado", "-d", help="Registro detallado.")


@app.callback()
def principal(detallado: bool = OpcionDetalle) -> None:
    configurar_registro(detallado)


@app.command("estado-airflow")
def airflow_status() -> None:
    """Inventario de solo lectura: misma base, metadata Airflow aislada en su esquema."""
    from sqlalchemy import create_engine, text

    from etl.bd.airflow_layout_v1 import LAYOUT, assert_reviewed, inventory

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as c:
            c.execute(text("SET TRANSACTION READ ONLY"))
            result = {name: inventory(c, name) for name in ("public", "airflow")}
            if result["airflow"]["table_count"]:
                assert_reviewed(c, result["airflow"])
            result["expected_tables"] = len(LAYOUT["tables"])
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@historico_app.command("financieros")
def historico_financieros() -> None:
    """Estados financieros SCVS 2012-2025 (todas las cuentas, todos los ramos)."""
    from etl.fuentes import financial_statements as paso

    for resultado in paso.run():
        typer.echo(paso.result_dict(resultado))


@historico_app.command("cruzar-ruc")
def match_companies(fuente: str) -> None:
    """Integra archivos oficiales locales SRI o SERCOP con la cohorte por RUC."""
    from etl.fuentes.registro_empresarial import integrate

    typer.echo(json.dumps(integrate(fuente)))


@historico_app.command("validar-existentes")
def validate_existing(producto: str) -> None:
    """Verifica artefactos ya generados sin materializar ni activar datos."""
    from etl.procesamiento.existing_outputs import verify_existing

    typer.echo(json.dumps(verify_existing(producto)))


@historico_app.command("validar-plata")
def historico_validar_plata() -> None:
    """Audita Parquet financieros existentes y cobertura BI sin regenerar."""
    from etl.procesamiento import validation

    result = validation.run()
    typer.echo(json.dumps(result, ensure_ascii=False, default=str, indent=2))
    if result["errors"]:
        raise typer.Exit(1)


@historico_app.command("ranking")
def historico_ranking() -> None:
    """Ranking SCVS 2012-2025."""
    from etl.fuentes import rankings as paso

    for resultado in paso.run():
        typer.echo(paso.result_dict(resultado))


@historico_app.command("seleccionar")
def historico_seleccionar(
    anterior: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    destino: Annotated[Path, typer.Option()] = config.DATOS / "seleccion/cohorte",
) -> None:
    """Adopta BI 2025 tras validar diferencias; referencia anterior desde Git o CSV."""
    from etl.procesamiento.selection import select_cohort

    typer.echo(json.dumps(select_cohort(anterior, destino), ensure_ascii=False, indent=2))


@historico_app.command("recuperar-cohorte")
def historico_recuperar_cohorte(
    cohorte: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option(help="Destino fuera de Plata histórico.")],
    plan: Annotated[bool, typer.Option(help="Muestra entradas y espacio sin procesar.")] = False,
) -> None:
    """Recupera todas las columnas por fuente 2012–2025, sin consolidarlas."""
    from etl.procesamiento.recovery import extract_history, plan_recovery

    result = plan_recovery(cohorte, destino) if plan else extract_history(cohorte, destino)
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@historico_app.command("auditar-recuperacion")
def historico_auditar_recuperacion(
    recuperacion: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    cohorte: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option()],
) -> None:
    """Audita hashes, claves, cobertura y todas las variables sin generar Gold."""
    from etl.procesamiento.audit import audit_recovery

    result = audit_recovery(recuperacion, cohorte, destino)
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if result["errors"]:
        raise typer.Exit(1)


@historico_app.command("analizar-variables")
def historico_analizar_variables(
    recuperacion: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    auditoria: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    destino: Annotated[Path, typer.Option()],
) -> None:
    """Perfila todas las variables por ramo y compara fuentes; no genera Gold."""
    from etl.procesamiento.analysis import analyze_variables

    typer.echo(
        json.dumps(
            analyze_variables(recuperacion, auditoria, destino), ensure_ascii=False, indent=2
        )
    )


@historico_app.command("plan-consolidacion")
def historico_plan_consolidacion(
    recuperacion: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    auditoria: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    analisis: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    destino: Annotated[Path, typer.Option()],
) -> None:
    """Prepara contratos y reglas propuestas; no escribe Gold ni ejecuta SQL."""
    from etl.procesamiento.consolidation import plan_consolidation

    result = plan_consolidation(recuperacion, auditoria, analisis, destino)
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@historico_app.command("atributos")
def historico_atributos() -> None:
    """bi_ranking, bi_compania, bi_ciiu, bi_segmento, indicadores_sector."""
    from etl.fuentes import attributes as paso

    typer.echo(paso.run())


@historico_app.command("bce")
def historico_bce() -> None:
    """Cuentas nacionales del BCE (6 xlsx), formato largo."""
    from etl.fuentes import bce as paso

    typer.echo(paso.run())


@historico_app.command("cargar-pib")
def load_annual_pib() -> None:
    """Concilia el PIB nominal en PostgreSQL sin materializar Gold."""
    from sqlalchemy import create_engine

    from etl.fuentes.bce_pib import annual_rows, load_pib

    rows = annual_rows(config.CRUDO / "bce/cuentas_nacionales")
    with create_engine(config.database_url()).begin() as connection:
        changes = load_pib(connection, rows)
    typer.echo(json.dumps({"filas": len(rows), "cambios": changes}))


@historico_app.command("construir-vista-pib")
def build_annual_pib() -> None:
    """Ejecuta solo la vista y prueba del PIB en el proyecto dbt compartido."""
    import os
    import subprocess
    import sys

    from sqlalchemy.engine import make_url

    from etl.publicacion.gold_schema import CONTRACT

    url = make_url(config.database_url())
    project = str(config.RAIZ / "analytics")
    target = str(config.RAIZ / ".local/dbt/bce")
    subprocess.run(
        [
            str(Path(sys.executable).with_name("dbt")),
            "build",
            "--project-dir",
            project,
            "--profiles-dir",
            project,
            "--select",
            "bce_pib_anual",
            "--log-path",
            target,
            "--vars",
            json.dumps({"gold_content_contract": CONTRACT, "build_bce": True}),
        ],
        env={
            **os.environ,
            "DBT_HOST": url.host,
            "DBT_PORT": str(url.port),
            "DBT_USER": url.username,
            "DBT_DBNAME": url.database,
            "DBT_ENV_SECRET_PASSWORD": url.password,
            "DBT_TARGET_PATH": target,
            "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
        },
        check=True,
    )


@historico_app.command("reem")
def historico_reem() -> None:
    """Microdatos INEC REEM (empresas 2006-2025, establecimientos 2025), streaming."""
    from etl.fuentes import reem as paso

    typer.echo(paso.run())


@historico_app.command("reem-tabulados")
def historico_reem_tabulados() -> None:
    """Cuadros pre-agregados del INEC REEM (contexto, no sustituye los microdatos)."""
    from etl.fuentes import reem_tabulados as paso

    typer.echo(paso.run())


@historico_app.command("todo")
def historico_todo() -> None:
    """Corre los seis pasos anteriores en orden."""
    from etl.fuentes import attributes, bce, financial_statements, reem, reem_tabulados
    from etl.fuentes import rankings as ranking_hist

    financial_statements.run()
    ranking_hist.run()
    attributes.run()
    bce.run()
    reem.run()
    reem_tabulados.run()


if __name__ == "__main__":
    app()
