"""Datos abiertos: preparación local, verificación de publicación y sincronización con CKAN.

Nada se publica en servicios externos sin `--aplicar` y credenciales explícitas."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from etl import config
from etl.common import write_json_atomic


def _catalogo(huella: str | None):
    import re

    carpeta = config.DATOS / "seleccion/ckan"
    if huella is not None:
        if not re.fullmatch("[0-9a-f]{64}", huella):
            raise typer.BadParameter("Huella Gold inválida")
        archivo = carpeta / f"{huella}.json"
    else:
        opciones = list(carpeta.glob("*.json"))
        if len(opciones) > 1:
            raise typer.BadParameter("Hay varias versiones. Indica --huella con la versión Gold")
        archivo = opciones[0] if opciones else None
    if not archivo or not archivo.is_file():
        raise typer.BadParameter("Falta el catálogo de esta versión. Ejecuta preparar-ckan")
    paquetes = json.loads(archivo.read_text(encoding="utf-8"))
    if not paquetes or any(p.get("version") != archivo.stem for p in paquetes):
        raise typer.BadParameter("La versión de los paquetes no coincide con la huella")
    return archivo, paquetes


def publish_catalog(
    huella: Annotated[str | None, typer.Option()] = None,
    aplicar: bool = typer.Option(False, help="Escribe en CKAN; por defecto solo simula"),
) -> None:
    """Sincroniza los paquetes preparados con CKAN (CKAN_API_URL y CKAN_API_KEY en .env)."""
    import os

    from dotenv import dotenv_values

    from etl.publicacion.ckan import (
        ckan_action_client,
        dry_run_client,
        sync_packages,
        validate_package,
    )

    settings = {**dotenv_values(config.RAIZ / ".env"), **os.environ}

    _, packages = _catalogo(huella)
    if any(validate_package(p) for p in packages):
        raise typer.BadParameter("Revisa los errores con validar-catalogo antes de publicar")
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
    from etl.publicacion.ckan import validate_package
    from etl.publicacion.open_data import ckan_package

    problems = {}
    for folder in sorted(p for p in target.iterdir() if (p / "metadatos.json").is_file()):
        package = ckan_package(json.loads((folder / "metadatos.json").read_text("utf-8")),
                               base_url)  # fmt: skip
        if issues := validate_package(package):
            problems[folder.name] = issues
    result["ckan"] = {"paquetes_validos": sum(1 for p in target.iterdir() if (
        p / "metadatos.json").is_file()) - len(problems), "problemas": problems}  # fmt: skip
    if dcat:
        write_json_atomic(target / "catalogo.dcat.jsonld", dcat_catalog(target, base_url), 1)
    print(json.dumps(result, ensure_ascii=False, indent=1))


def validate_catalog(huella: Annotated[str | None, typer.Option()] = None) -> None:
    """Valida los paquetes CKAN preparados contra el contrato de metadatos (solo lectura)."""
    from etl.publicacion.ckan import is_public, validate_package

    archivo, packages = _catalogo(huella)
    problems = {p["name"]: issues for p in packages if (issues := validate_package(p))}
    print(json.dumps({
        "archivo": archivo.name,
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

    def technology_procurement():
        import csv

        folder = config.PLATA / "historico/sercop/tecnologia"
        document = json.loads((folder / "indicadores.json").read_text(encoding="utf-8"))
        annual = ["anio", "procesos", "procesos_tecnologicos", "participacion_procesos",
                  "monto_adjudicado_usd", "monto_contratado_sin_atipicos_usd",
                  "participacion_10_mayores", "contratos_atipicos", "componentes_tecnologicos",
                  "candidatos_solo_texto"]  # fmt: skip
        flags = ["inteligencia_artificial", "analitica_datos", "ciberseguridad", "nube",
                 "gobierno_digital"]  # fmt: skip
        annual_rows = [[y[c] for c in annual] + [y["subcategorias"].get(f, 0) for f in flags]
                       for y in document["anios"]]  # fmt: skip
        category_rows = [[int(year), category, v["procesos"], v["monto_adjudicado_usd"]]
                         for category, years in document["por_categoria"].items()
                         for year, v in years.items()]  # fmt: skip
        with (folder / "procesos.csv").open(encoding="utf-8") as stream:
            reader = csv.reader(stream)
            columns = next(reader)
            keep = [i for i, c in enumerate(columns) if c != "alcance"]
            processes = [[row[i] for i in keep] for row in reader if row[columns.index(
                "alcance")] == "principal"]  # fmt: skip
        origins = {p["archivo"]: p["anio"] for p in document["paquetes"]}
        resource = {"licencia": "CC-BY-3.0-EC", "origen_sha256": origins,
                    "periodo": "2015–2026 (2026 parcial)"}  # fmt: skip
        return {
            "recursos": [
                {"archivo": "sercop_tic_anual.csv", "columnas": annual + flags,
                 "filas": annual_rows, "filas_fuente": len(annual_rows), **resource},
                {"archivo": "sercop_tic_por_categoria.csv",
                 "columnas": ["anio", "categoria", "procesos", "monto_adjudicado_usd"],
                 "filas": category_rows, "filas_fuente": len(category_rows), **resource},
                {"archivo": "sercop_tic_procesos.csv", "columnas": [columns[i] for i in keep],
                 "filas": processes, "filas_fuente": len(processes), **resource},
            ],
            "diccionario": [
                ["categoria, grupo", "Categoría por el CPC de los ítems (TECH_CPC); grupo: "
                 "hardware, telecomunicaciones, software y servicios de TI, datos"],
                ["banderas", "Subcategorías por palabras clave: inteligencia_artificial, "
                 "analitica_datos, ciberseguridad, nube, gobierno_digital (indicativas)"],
                ["cpc_evidencia", "Códigos CPC tecnológicos de los ítems del proceso"],
                ["monto_adjudicado", "Valor corregido o monto de la adjudicación (USD)"],
                ["monto_contratado, contrato_atipico, atipico_por_cantidad",
                 "Contrato mayor que 10 veces su adjudicación; si equivale a la adjudicación "
                 "por la cantidad del ítem se marca atipico_por_cantidad"],
                ["revisar", "Proceso tecnológico cuyo objeto menciona combustible, obra, "
                 "alimentos o vehículos"],
            ],
            "metodologia": document["metodo"]["principal"] + "; " + document["metodo"]["montos"]
            + ". " + document["limites"],
            "procedencia": {"paquetes": origins,
                            "verificacion_atipicos": document["verificacion_atipicos"]},
        }  # fmt: skip

    def digital_procedures():
        document = json.loads(
            (config.PLATA / "historico/gobierno_digital/tramites.json").read_text(encoding="utf-8")
        )
        measures = ["tramites", "con_enlace_en_linea", "completos_en_linea", "con_costo",
                    "mediana_requisitos", "atencion_24_horas"]  # fmt: skip
        types = [[document["instantanea"], k, *[v[m] for m in measures]]
                 for k, v in document["por_tipo_institucion"].items()]  # fmt: skip
        cantons = document.get("gad_municipales", {}).get("cantones", [])
        canton_columns = ["codigo_canton", "canton", "tramites", "con_enlace_en_linea"]
        resource = {"licencia": "CC-BY", "origen_sha256": document["instantanea"],
                    "periodo": document["instantanea"]}  # fmt: skip
        return {
            "recursos": [
                {"archivo": "gobec_por_tipo_institucion.csv",
                 "columnas": ["instantanea", "tipo_institucion", *measures], "filas": types,
                 "filas_fuente": len(types), **resource},
                {"archivo": "gobec_por_canton.csv", "columnas": ["instantanea", *canton_columns],
                 "filas": [[document["instantanea"], *[r[c] for c in canton_columns]]
                           for r in cantons], "filas_fuente": len(cantons), **resource},
            ],
            "diccionario": [
                ["con_enlace_en_linea", "Proporción de trámites con enlace a un servicio digital"],
                ["completos_en_linea", "Proporción marcada como completa en línea por la "
                 "institución"],
                ["con_costo", "Proporción de trámites con costo"],
                ["mediana_requisitos", "Mediana de requisitos obligatorios listados"],
                ["codigo_canton", "Código DPA del cantón del GAD (asociación por nombre)"],
            ],
            "metodologia": document["limites"],
            "procedencia": {"fuente": "https://www.gob.ec/api/v1/",
                            "instantaneas": document["instantaneas"]},
        }  # fmt: skip

    def openalex_research():
        document = json.loads(
            (config.PLATA / "historico/investigacion/openalex_ia.json").read_text(encoding="utf-8")
        )
        columns = list(document["serie"][0])
        institutions = [[r["institucion"], r["trabajos"]]
                        for r in document["instituciones_ecuatorianas"]]  # fmt: skip
        resource = {"licencia": "CC0-1.0", "origen_sha256": document["consulta"],
                    "periodo": "2015–2025"}  # fmt: skip
        return {
            "recursos": [
                {"archivo": "openalex_ia_anual.csv", "columnas": columns,
                 "filas": [[r[c] for c in columns] for r in document["serie"]],
                 "filas_fuente": len(document["serie"]), **resource},
                {"archivo": "openalex_ia_instituciones.csv",
                 "columnas": ["institucion", "trabajos_ia_estricta_2015_2025"],
                 "filas": institutions, "filas_fuente": len(institutions), **resource},
            ],
            "diccionario": [[k, v or "todos los trabajos con autoría ecuatoriana"]
                            for k, v in document["definiciones"].items()],
            "metodologia": document["limites"],
            "procedencia": {"consultas": document["consultas"]},
        }  # fmt: skip

    def acti_innovation():
        document = json.loads(
            (config.PLATA / "historico/inec/acti/2012_2014.json").read_text(encoding="utf-8")
        )
        columns = ["tabla", "titulo", "dimension", "categoria", "columna", "valor"]
        rows = []
        for key, tables in document["tablas"].items():
            for table in tables:
                heads = table["encabezado"] or []
                for row in table["filas"]:
                    for i, value in enumerate(row["valores"]):
                        column = heads[i + 1] if i + 1 < len(heads) else str(i)
                        rows.append([key, table["titulo"], heads[0] if heads else "",
                                     row["categoria"], column, value])  # fmt: skip
        return {
            "recursos": [
                {"archivo": "acti_2012_2014_tabulados.csv", "columnas": columns, "filas": rows,
                 "filas_fuente": len(rows), "licencia": "CC-BY-4.0", "periodo": "2012–2014"},
            ],
            "diccionario": [
                ["tabla", "Clave del tabulado (gasto_acti, actividades_de_innovacion, etc.)"],
                ["dimension", "Encabezado de la primera columna (sector, tamaño, actividad)"],
                ["columna", "Año, actividad o «%» según el tabulado"],
                ["valor", "Valor oficial; los porcentajes se expresan como proporción"],
            ],
            "metodologia": document["poblacion_innovacion"] + " " + " ".join(document["limites"]),
            "procedencia": {"url": document["url"]},
        }  # fmt: skip

    def senae_trade():
        document = json.loads(
            (config.PLATA / "historico/senae/importaciones.json").read_text(encoding="utf-8")
        )
        resource = {"licencia": "CC-BY-4.0", "periodo": "2013–2026"}
        annual = ["anio", "meses", "lineas", "fob_total_usd", "fob_tic_usd", "participacion_tic"]
        courier_file = config.PLATA / "historico/senae/importaciones_simplificado.json"
        courier = (json.loads(courier_file.read_text(encoding="utf-8"))
                   if courier_file.is_file() else None)  # fmt: skip
        ict = ["anio", "categoria", "lineas", "fob", "cif"]
        monthly = ["mes", "categoria", "lineas", "fob", "cif", "peso_neto_kg"]
        origins = [
            [int(y), r["pais"], r["fob_tic_usd"]]
            for y, rows in document["principales_origenes_tic"].items()
            for r in rows
        ]
        chapters = [
            [r["anio"], r["capitulo"], r["fob_usd"]] for r in document["capitulos_por_anio"]
        ]
        return {
            "recursos": [
                {"archivo": "senae_importaciones_anual.csv", "columnas": annual,
                 "filas": [[r[c] for c in annual] for r in document["anual"]],
                 "filas_fuente": len(document["anual"]), **resource},
                {"archivo": "senae_tic_por_anio.csv", "columnas": ict,
                 "filas": [[r[c] for c in ict] for r in document["tic_por_anio_y_categoria"]],
                 "filas_fuente": len(document["tic_por_anio_y_categoria"]), **resource},
                {"archivo": "senae_tic_por_mes.csv", "columnas": monthly,
                 "filas": [[r[c] for c in monthly] for r in document["tic_por_mes"]],
                 "filas_fuente": len(document["tic_por_mes"]), **resource},
                {"archivo": "senae_tic_origenes.csv", "columnas": ["anio", "pais", "fob_tic_usd"],
                 "filas": origins, "filas_fuente": len(origins), **resource},
                {"archivo": "senae_capitulos.csv", "columnas": ["anio", "capitulo", "fob_usd"],
                 "filas": chapters, "filas_fuente": len(chapters), **resource},
                *([{"archivo": "senae_simplificado_anual.csv", "columnas": annual,
                    "filas": [[r[c] for c in annual] for r in courier["anual"]],
                    "filas_fuente": len(courier["anual"]), **resource}] if courier else []),
            ],
            "diccionario": [
                ["senae_simplificado_anual", "Régimen simplificado: envíos por courier y correo"],
                ["fob / fob_usd", "Valor FOB declarado en dólares"],
                ["cif", "Valor CIF declarado en dólares"],
                ["categoria", "Categoría de bienes TIC (aproximación OCDE por partidas)"],
                ["capitulo", "Capítulo del arancel (dos primeros dígitos de la subpartida)"],
                ["participacion_tic", "FOB de bienes TIC sobre FOB total del año"],
            ],
            "metodologia": document["bienes_tic"]["definicion"] + ". " + " ".join(
                document["limites"]),
            "procedencia": {"recibos": document["recibos"]},
        }  # fmt: skip

    loaders = {
        "senae-importaciones-tic": senae_trade,
        "inec-acti-innovacion-2012-2014": acti_innovation,
        "openalex-investigacion-ia": openalex_research,
        "gobec-tramites-digitales": digital_procedures,
        "sercop-contratacion-tecnologica": technology_procurement,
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


def register(app: typer.Typer) -> None:
    app.command("publicar-catalogo")(publish_catalog)
    app.command("verificar-publicacion")(verify_open_data_publication)
    app.command("validar-catalogo")(validate_catalog)
    app.command("preparar-datos-abiertos")(prepare_open_data)
