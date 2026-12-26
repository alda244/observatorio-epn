import csv
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

import typer

from etl import config


def historico_vigilar_fuentes(
    destino: Annotated[Path, typer.Option(help="Directorio del estado y del registro")] = (
        config.DATOS / "ejecuciones/vigilancia"
    ),
) -> None:
    """Detecta archivos nuevos o modificados, verifica integridad, frescura y calidad.

    No reprocesa: deja un informe (`ultimo.json`) y una línea por ejecución en `registro.jsonl`.
    Sale con código 1 si hay alertas críticas, para que Airflow lo marque como fallido."""
    from sqlalchemy import create_engine, text

    from etl.procesamiento.source_watch import (
        freshness,
        manifest_integrity,
        processing_plan,
        quality_alerts,
        scan_files,
        structure_changes,
        structure_signature,
    )

    root = config.DATOS / "crudo"
    destino.mkdir(parents=True, exist_ok=True)
    state_file, report_file = destino / "estado_archivos.json", destino / "ultimo.json"
    previous_state = json.loads(state_file.read_text()) if state_file.is_file() else {}
    previous_report = json.loads(report_file.read_text()) if report_file.is_file() else {}
    first_run = not previous_state
    state, changes = scan_files(root, previous_state)
    for key, info in state.items():
        if "estructura" not in info:
            info["estructura"] = structure_signature(root / key)
    structure = (
        structure_changes([*changes["nuevos"], *changes["modificados"]], state, previous_state)
        if not first_run
        else []
    )
    with (root / "MANIFEST.csv").open(encoding="utf-8") as stream:
        manifest = list(csv.DictReader(stream))
    integrity = manifest_integrity(manifest, state)
    fresh = freshness(state, manifest, date.today())

    discovery_file = config.DATOS / "seleccion/perfiles_corporativos/universo_con_dominios.csv"
    discovery = {}
    if discovery_file.is_file():
        with discovery_file.open(encoding="utf-8") as stream:
            discovery = {
                r["expediente"]: (r["estado_descubrimiento"], r["evidencia"])
                for r in csv.DictReader(stream)
            }
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            cohort = connection.execute(
                text("SELECT count(*) FROM public.v_ficha_empresa")
            ).scalar()
            profiles = connection.execute(
                text("""
                    SELECT expediente::text, estado_descubrimiento,
                           coalesce(evidencia_descubrimiento, ''),
                           estado_verificacion = 'completo'
                             OR (descripcion IS NOT NULL)::int + (mision IS NOT NULL)::int
                              + (vision IS NOT NULL)::int + (productos IS NOT NULL)::int
                              + (servicios IS NOT NULL)::int + (logo IS NOT NULL)::int
                              + (correo_corporativo IS NOT NULL OR telefono IS NOT NULL)::int >= 3
                    FROM public.perfil_empresa
                """)
            ).all()
            directory_cut = connection.execute(
                text("SELECT max(corte_directorio) FROM public.v_ficha_empresa")
            ).scalar()
    finally:
        engine.dispose()
    verified = [p for p in profiles if p[1] == "verificado"]
    differences = sum(
        1 for p in profiles if discovery and discovery.get(p[0]) not in (None, (p[1], p[2]))
    )
    metrics = {
        "empresas_cohorte": cohort,
        "sitios_verificados": len(verified),
        "perfiles_ricos_o_completos": sum(1 for p in verified if p[3]),
        "diferencias_csv_base": differences,
        "corte_directorio": str(directory_cut) if directory_cut else None,
    }
    alerts = quality_alerts(metrics, previous_report.get("metricas"))
    alerts += [{"nivel": "critico", "indicador": "integridad", **i} for i in integrity]
    alerts += [
        {"nivel": "aviso", "indicador": "frescura", "fuente": s, **v}
        for s, v in fresh.items()
        if v["estado"] == "desactualizada"
    ]
    alerts += [
        {
            "nivel": "critico"
            if s.get("columnas_ausentes") or s.get("cambio") == "miembro_ausente"
            else "aviso",
            "indicador": "estructura",
            **s,
        }
        for s in structure
    ]
    plan = processing_plan(changes, structure) if not first_run else []
    report = {
        "fecha": datetime.now(UTC).isoformat(),
        "primera_ejecucion": first_run,
        "archivos": len(state),
        "cambios": {k: v[:50] for k, v in changes.items()} if not first_run else {},
        "conteo_cambios": {k: len(v) for k, v in changes.items()} if not first_run else {},
        "frescura": fresh,
        "metricas": metrics,
        "alertas": alerts,
        "criticas": sum(1 for a in alerts if a["nivel"] == "critico"),
        "cambios_estructura": structure,
        "propuesta_procesamiento": plan,
        "accion_sugerida": sorted(
            {k.split("/", 1)[0] for k in [*changes["nuevos"], *changes["modificados"]]}
        )
        if not first_run
        else [],
    }
    state_file.write_text(json.dumps(state), encoding="utf-8")
    temp = report_file.with_suffix(".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(report_file)
    with (destino / "registro.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(
            json.dumps(
                {k: report[k] for k in ("fecha", "archivos", "conteo_cambios", "criticas")}
                | {"avisos": len(alerts) - report["criticas"]},
                ensure_ascii=False,
            )
            + "\n"
        )
    typer.echo(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    if report["criticas"]:
        raise typer.Exit(code=1)


def historico_publicar_calidad(
    destino: Annotated[Path, typer.Option(help="Directorio de las auditorías de calidad")] = (
        config.DATOS / "ejecuciones/calidad"
    ),
    reutilizar: Annotated[
        bool, typer.Option(help="Reutiliza auditorías financieras y de fuentes ya generadas")
    ] = False,
) -> None:
    """Consolida las auditorías existentes en `tablero.json` para el panel de calidad.

    Solo lectura: ejecuta (o reutiliza) `auditar-calidad-financiera` y `auditar-fuentes-empresa` y
    añade rechazados del ranking SCVS, calidad REEM, evaluación de perfiles y variantes."""
    import polars as pl

    from etl.commands.company_profiles import historico_auditar_fuentes_empresa
    from etl.commands.gold import historico_auditar_calidad_financiera

    destino.mkdir(parents=True, exist_ok=True)
    financial, sources = destino / "financiera.json", destino / "fuentes.json"
    if not (reutilizar and financial.is_file()):
        historico_auditar_calidad_financiera(destino=financial)
    if not (reutilizar and sources.is_file()):
        historico_auditar_fuentes_empresa(destino=sources)

    def stamp(path: Path) -> str | None:
        if not path.is_file():
            return None
        return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()

    rejected = {}
    for path in sorted(
        (config.DATOS / "plata/historico/scvs/rankings").glob("*/ranking_rechazados.parquet")
    ):
        rejected[path.parent.name] = pl.scan_parquet(path).select(pl.len()).collect().item()
    reem_file = config.DATOS / "plata/historico/inec/reem/resumen.json"
    reem = json.loads(reem_file.read_text()) if reem_file.is_file() else {}
    reem_quality = {
        resource: {
            k: v[k]
            for k in ("rows_in", "rows_accepted", "rows_rejected", "claves_duplicadas")
            if k in v
        }
        for group in reem.values()
        if isinstance(group, dict)
        for resource, v in group.items()
        if isinstance(v, dict) and "rows_in" in v
    }
    evaluation_file = config.DATOS / "seleccion/perfiles_corporativos/evaluacion_calidad.json"
    evaluation = json.loads(evaluation_file.read_text()) if evaluation_file.is_file() else {}
    variants_file = config.DATOS / "plata/variantes_financieras/resumen.json"
    variants = json.loads(variants_file.read_text()) if variants_file.is_file() else {}
    sales_file = config.DATOS / "plata/historico/sri/ventas/calidad.json"
    sales = json.loads(sales_file.read_text()) if sales_file.is_file() else {}
    sales_years = [
        {k: y[k] for k in ("anio", "edicion_diccionario", "filas", "meses_ausentes",
                           "sector_vacio", "codigos_no_ciiu", "valores_nd", "celdas_vacias",
                           "identidades", "definiciones_candidatas_usd") if k in y}
        for y in sales.get("anios", [])
    ]  # fmt: skip
    board = {
        "generado_en": datetime.now(UTC).isoformat(),
        "secciones": {
            "financiera": {
                "comando": "etl historico auditar-calidad-financiera",
                "fecha": stamp(financial),
                "datos": json.loads(financial.read_text()),
            },
            "fuentes": {
                "comando": "etl historico auditar-fuentes-empresa",
                "fecha": stamp(sources),
                "datos": json.loads(sources.read_text()),
            },
            "rechazados_ranking_scvs": {
                "comando": "etl historico ranking (Plata)",
                "datos": rejected,
            },
            "reem": {
                "comando": "etl historico reem",
                "fecha": stamp(reem_file),
                "datos": reem_quality,
            },
            "perfiles": {
                "comando": "etl historico evaluar-perfiles",
                "fecha": stamp(evaluation_file),
                "datos": {
                    k: evaluation.get(k) for k in ("calidad_semantica", "errores_de_captura")
                },
            },
            "ventas_sri": {
                "comando": "etl historico ventas-sri",
                "fecha": stamp(sales_file),
                "datos": {
                    "anios": sales_years,
                    "definicion_ventas_locales": sales.get("definicion_ventas_locales"),
                    "contraste_externo": sales.get("contraste_externo"),
                },
            },
            "fuentes_contexto": {
                "comando": "etl historico enemdu-tic | mintel-nmcis | mintel-enhd | "
                "sri-economia-digital | senadi-patentes | sercop-nacional",
                "datos": context_quality(config.DATOS / "plata/historico"),
            },
            "controles_independientes": {
                "comando": "etl historico publicar-calidad (SERCOP CSV y JSON; REEM y SRI)",
                "datos": independent_controls(config.DATOS / "plata/historico"),
                "lectura": "SERCOP: el CSV y el JSON deben coincidir en años cerrados. REEM/SRI: "
                "el REEM usa ventas de los formularios 101 y 102 de empresas; el formulario 104 "
                "incluye a todos los declarantes del IVA, por lo que se espera una proporción "
                "estable menor que 1, no igualdad.",
            },
            "inventario": {
                "comando": "etl historico publicar-calidad (manifiesto, Plata y PostgreSQL)",
                "datos": data_inventory(),
            },
            "variantes": {
                "comando": "etl historico calcular-variantes-financieras",
                "fecha": stamp(variants_file),
                "datos": {"version": variants.get("version"), "matriz": variants.get("matriz", [])},
            },
        },  # fmt: skip
        "nota": (
            "Cobertura, alertas y evidencia automática; no son precisión independiente. Cada "
            "sección indica el comando que la produce y su fecha."
        ),
    }
    target = destino / "tablero.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(board, ensure_ascii=False, default=str), encoding="utf-8")
    temp.replace(target)
    typer.echo(json.dumps({"status": "calidad_publicada", "destino": str(target),
                           "secciones": list(board["secciones"])}, ensure_ascii=False))  # fmt: skip


def historico_conciliar_cobertura(
    destino: Annotated[Path | None, typer.Option(help="JSON de evidencia (opcional)")] = None,
) -> None:
    """Concilia la cobertura financiera con definiciones explícitas (solo lectura).

    Misma versión Gold activa y cohorte para todas las cifras: empresas por año con fila, con
    ventas y con ventas positivas; historia completa con cada definición; ceros frente a no
    reportados; diferencias en ambas direcciones entre la historia completa por fila y las ventas
    del primer año, y huecos intermedios de ventas. Incluye los años de las ediciones TIC."""
    from sqlalchemy import create_engine, text

    from etl.procesamiento.coverage import coverage

    years = range(2012, 2026)
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
            c.execute(text("SET TRANSACTION READ ONLY"))
            release = c.execute(
                text("SELECT release_key, release_id FROM public.v_gold_release WHERE active")
            ).one()
            cohort = c.execute(
                text("SELECT count(*) FROM public.v_gold_empresa WHERE release_key=:r"),
                {"r": release[0]},
            ).scalar()
            rows = c.execute(
                text("""
                    SELECT expediente, anio::int,
                           bool_or(status = 'reported'),
                           max(status) FILTER (WHERE concept = 'ventas'
                                               AND scope = 'sales_revenue'),
                           max(value_exact::float) FILTER (WHERE concept = 'ventas'
                               AND scope = 'sales_revenue' AND status = 'reported')
                    FROM public.v_gold_medida_conciliada
                    WHERE release_key = :r
                    GROUP BY 1, 2"""),
                {"r": release[0]},
            ).all()
            only_rows = coverage(rows, years)["_conjuntos"]
            difference = sorted(
                only_rows["historia_completa_fila"] - only_rows[f"ventas_{years[0]}"]
            )
            first_sales = dict(
                c.execute(
                    text("""
                        SELECT primero, count(*) FROM (
                            SELECT expediente, min(anio)::int AS primero
                            FROM public.v_gold_medida_conciliada
                            WHERE release_key = :r AND concept = 'ventas' AND status = 'reported'
                              AND expediente = ANY(:e)
                            GROUP BY 1) x GROUP BY 1 ORDER BY 1"""),
                    {"r": release[0], "e": difference},
                ).all()
            )
    finally:
        engine.dispose()
    result = coverage(rows, years)
    result.pop("_conjuntos")
    result["comparacion_historia_completa_fila_vs_ventas_primer_anio"][
        "primer_anio_con_ventas_de_la_diferencia"
    ] = first_sales
    series_file = config.DATOS / "plata/historico/inec/enesem_tic/serie.json"
    tic = json.loads(series_file.read_text()) if series_file.is_file() else {"ediciones": []}
    report = {
        "version_gold": release[1],
        "cohorte": cohort,
        **result,
        "tic_ediciones": [
            {"archivo": e["archivo"], "anios": e["anios"], "esquema": e["esquema"]}
            for e in tic["ediciones"]
        ],
        "tic_anios": sorted({y for e in tic["ediciones"] for y in e["anios"]}),
    }
    text_report = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    if destino:
        destino.write_text(text_report + "\n", encoding="utf-8")
    typer.echo(text_report)


def data_inventory() -> dict:
    """Cuántos datos hay y dónde: Bronce por fuente (manifiesto), Plata por carpeta, filas por
    tabla de PostgreSQL, registros por fuente y año, perfiles por estado y productos abiertos."""
    import csv
    import shutil
    from collections import defaultdict

    from sqlalchemy import create_engine, text

    bronze: dict = defaultdict(lambda: {"archivos": 0, "bytes": 0, "en_disco": 0})
    with (config.CRUDO / "MANIFEST.csv").open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            source = row["archivo"].split("/", 1)[0]
            path = config.CRUDO / row["archivo"]
            bronze[source]["archivos"] += 1
            if path.is_file():
                bronze[source]["en_disco"] += 1
                bronze[source]["bytes"] += path.stat().st_size
    silver: dict = defaultdict(lambda: {"archivos": 0, "bytes": 0})
    for path in (config.PLATA / "historico").rglob("*"):
        if path.is_file():
            folder = path.relative_to(config.PLATA / "historico").parts[0]
            silver[folder]["archivos"] += 1
            silver[folder]["bytes"] += path.stat().st_size
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 5})
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        tables = (
            connection.execute(
                text("""
            SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r' ORDER BY 1""")
            )
            .scalars()
            .all()
        )
        rows = {t: connection.execute(text(f'SELECT count(*) FROM public."{t}"')).scalar()
                for t in tables}  # fmt: skip
        sizes = dict(connection.execute(text("""
            SELECT n.nspname, sum(pg_total_relation_size(c.oid))::bigint
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind IN ('r', 'm') GROUP BY 1""")).all())  # fmt: skip
        database = connection.execute(text(
            "SELECT pg_database_size(current_database())")).scalar()  # fmt: skip
        registries = [
            dict(r)
            for r in connection.execute(
                text("""
            SELECT fuente, coalesce(left(periodo, 4), 'sin_periodo') AS anio, count(*) AS registros,
                   count(DISTINCT expediente) AS empresas
            FROM public.registro_empresa_fuente GROUP BY 1, 2 ORDER BY 1, 2""")
            ).mappings()
        ]
        profiles = dict(
            connection.execute(
                text("""
            SELECT estado_descubrimiento, count(*) FROM public.perfil_empresa GROUP BY 1""")
            ).all()
        )
        gold = dict(
            connection.execute(
                text("""
            SELECT anio, count(*) FROM public.gold_medida_conciliada
            WHERE release_key = (SELECT release_key FROM public.v_gold_release WHERE active)
            GROUP BY 1 ORDER BY 1""")
            ).all()
        )
    engine.dispose()
    catalog_file = config.DATOS / "publicacion/abiertos/catalogo.json"
    catalog = json.loads(catalog_file.read_text(encoding="utf-8")) if catalog_file.is_file() else {}
    disk = shutil.disk_usage(config.DATOS)
    return {
        "bronce_por_fuente": dict(sorted(bronze.items())),
        "plata_por_carpeta": dict(sorted(silver.items())),
        "postgresql": {
            "tamano_bytes": database,
            "bytes_por_esquema": sizes,
            "filas_por_tabla": rows,
            "registros_por_fuente_y_anio": registries,
            "perfiles_por_estado": profiles,
            "medidas_gold_activo_por_anio": gold,
        },  # fmt: skip
        "datos_abiertos": {
            "productos": catalog.get("conteo", {}).get("productos"),
            "recursos": catalog.get("conteo", {}).get("recursos"),
            "filas_por_conjunto": {
                c["identificador"]: c.get("filas")
                for c in catalog.get("conjuntos", [])
                if c.get("preparado")
            },
            "publicados": catalog.get("publicados", 0),
        },  # fmt: skip
        "disco": {"total_bytes": disk.total, "libre_bytes": disk.free},
    }


def independent_controls(plata: Path) -> list[dict]:
    """Controles cruzados entre fuentes independientes, una fila por control y año."""
    rows = []

    def load(relative: str) -> dict | None:
        path = plata / relative
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    csv_packages, json_packages = (
        load("sercop/nacional/agregado.json"),
        load("sercop/tecnologia/indicadores.json"),
    )
    if csv_packages and json_packages:
        tabular = {p["anio"]: p["procesos"] for p in csv_packages["paquetes"]}
        for package in json_packages["paquetes"]:
            year = package["anio"]
            if year in tabular:
                rows.append({
                    "control": "SERCOP: procesos del CSV tabular frente al JSON con ítems",
                    "anio": year, "valor_a": tabular[year], "valor_b": package["procesos"],
                    "diferencia_relativa": round((package["procesos"] - tabular[year])
                                                 / tabular[year], 6),
                })  # fmt: skip
    sales_files = sorted((plata / "sri/ventas").glob("20*.parquet"))
    if sales_files:
        import polars as pl
        from sqlalchemy import create_engine, text

        sri = dict(
            pl.concat([pl.read_parquet(f, columns=["anio", "total_ventas"]) for f in sales_files])
            .group_by("anio").agg(pl.col("total_ventas").sum()).iter_rows()
        )  # fmt: skip
        try:
            engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
            with engine.connect() as connection:
                reem = dict(connection.execute(text("""
                    SELECT anio, sum(value_repr::numeric) FROM public.v_gold_reem_estadistica
                    WHERE release_key = (SELECT release_key FROM public.v_gold_release
                                         WHERE active)
                      AND aggregation_level = 'national' AND population = 'national_enterprises'
                      AND variable = 'ventas_totales' GROUP BY 1""")).all())  # fmt: skip
            engine.dispose()
        except Exception:  # noqa: BLE001 (el tablero se publica aunque la base no responda)
            reem = {}
        for year in sorted(set(sri) & set(reem)):
            rows.append({
                "control": "Ventas del REEM (INEC) frente al total del formulario 104 (SRI)",
                "anio": year, "valor_a": float(reem[year]), "valor_b": float(sri[year]),
                "diferencia_relativa": round(float(reem[year]) / float(sri[year]) - 1, 4),
            })  # fmt: skip
    return rows


def watch_remote_sources() -> None:
    """Detecta ediciones nuevas en las fuentes externas (solo metadatos, sin descargar) y
    clasifica cada fuente por modo de actualización. Escribe ejecuciones/vigilancia/remota.json."""
    import csv
    import urllib.error
    import urllib.request
    from collections import Counter
    from datetime import date, datetime

    from etl.procesamiento.remote_watch import SOURCES, check

    agent = {"User-Agent": "ObservatorioEPN/1.0 (investigacion academica)"}

    def get_json(url: str) -> dict:
        for attempt in range(3):
            try:
                request = urllib.request.Request(url, headers=agent)
                with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                    return json.loads(response.read())
            except urllib.error.HTTPError as error:
                if error.code == 404:
                    return {"success": False}
                if attempt == 2:
                    raise
            except OSError:
                if attempt == 2:
                    raise
        return {}

    def head(url: str) -> int:
        request = urllib.request.Request(url, method="HEAD", headers=agent)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                return response.status
        except urllib.error.HTTPError as error:
            return error.code

    with (config.CRUDO / "MANIFEST.csv").open(encoding="utf-8") as stream:
        manifest = list(csv.DictReader(stream))
    known_urls = {r["url_origen"] for r in manifest}
    known_paths = {r["archivo"] for r in manifest}
    # Fuentes procesadas en flujo: su evidencia es el recibo (URL y SHA-256), no un archivo.
    for receipt in sorted((config.PLATA / "historico/senae").glob("partes*/*.json")):
        known_urls.add(json.loads(receipt.read_text(encoding="utf-8"))["recibo"]["url"])
        known_paths.add(f"senae/{receipt.name}")
    results = check(SOURCES, known_urls, known_paths, get_json, head, date.today().year + 1)
    modes = Counter(r["modo"] for r in results)
    automation = {m: {"fuentes": n, "proporcion": round(n / len(results), 3)}
                  for m, n in modes.most_common()}  # fmt: skip
    report = {"generado_en": datetime.now().isoformat(timespec="seconds"), "fuentes": results,
              "automatizacion": automation,
              "ediciones_nuevas": [r["fuente"] for r in results if r.get("edicion_nueva")],
              "errores": [r["fuente"] for r in results if r.get("error")]}  # fmt: skip
    target = config.DATOS / "ejecuciones/vigilancia/remota.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    typer.echo(json.dumps({"destino": str(target), "ediciones_nuevas": report["ediciones_nuevas"],
                           "errores": report["errores"], "automatizacion": automation},
                          ensure_ascii=False))  # fmt: skip


def context_quality(plata: Path) -> list[dict]:
    """Validaciones y alertas de las fuentes de contexto, una fila por fuente disponible."""
    from decimal import Decimal

    def load(relative: str) -> dict | None:
        path = plata / relative
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    pct = lambda v: f"{v * 100:.1f} %".replace(".", ",")  # noqa: E731
    rows = []
    if enemdu := load("inec/enemdu_tic/serie.json"):
        check = enemdu["validacion_porcentajes_oficiales"]
        rows.append({
            "fuente": "ENEMDU TIC (INEC)", "unidad": "Hogares y personas",
            "cobertura": ", ".join(enemdu["ediciones"]),
            "validacion": f"{check['comparaciones']} comparaciones con el tabulado oficial; "
            f"diferencia máxima {check['diferencia_maxima']:.1e}",
            "alertas": f"{len(enemdu['poblacion_publicada_distinta'])} celdas de población "
            "publicada distintas de los microdatos (2025 repite 2024)",
        })  # fmt: skip
    if cities := load("mintel/nmcis/agregado.json"):
        editions = cities["ediciones"]
        rates = [e["tasa_respuesta"] for e in editions.values()]
        excluded = [y for y, e in editions.items() if e["internet_hogares"].get("excluido")]
        correlations = [f"{c['correlacion']}".replace(".", ",") for c in cities["contraste_enemdu"]]
        rows.append({
            "fuente": "Ciudades inteligentes (MINTEL)", "unidad": "GAD municipales",
            "cobertura": ", ".join(editions),
            "validacion": "Columnas asignadas con el diccionario de cada edición; respuestas "
            f"faltantes aparte (tasa de respuesta {pct(min(rates))} a {pct(max(rates))})",
            "alertas": f"Internet cantonal excluido en {', '.join(excluded)}; correlación con "
            "la ENEMDU provincial "
            + "; ".join(correlations),
        })  # fmt: skip
    if skills := load("mintel/enhd/2021.json"):
        rows.append({
            "fuente": "Habilidades digitales (MINTEL)", "unidad": "Registro voluntario",
            "cobertura": skills["periodo"],
            "validacion": f"{skills['respuestas']} respuestas; sin columnas personales",
            "alertas": f"Grupos suprimidos (< {skills['minimo_por_grupo']}): "
            + ", ".join(f"{k} ({v})" for k, v in skills["grupos_suprimidos"].items()),
        })  # fmt: skip
    if registries := load("sri/economia_digital/catastros.json"):
        providers = registries["prestadores_servicios_digitales"]
        shared = registries["mercados_en_linea"]["ruc_repetidos_con_otra_razon_social"]
        rows.append({
            "fuente": "Catastros de economía digital (SRI)", "unidad": "Prestadores y sociedades",
            "cobertura": "corte de diciembre de 2026",
            "validacion": f"{providers['entradas']} entradas → "
            f"{providers['prestadores_distintos']} prestadores; sin RUC de personas naturales",
            "alertas": f"{len(shared)} RUC con dos razones sociales en mercados en línea",
        })  # fmt: skip
    if patents := load("senadi/patentes/agregado.json"):
        partial = [y for y, v in patents["anios"].items() if not v["completo"]]
        rows.append({
            "fuente": "Propiedad industrial (SENADI)", "unidad": "Solicitudes",
            "cobertura": f"{min(patents['anios'])}–{max(patents['anios'])}",
            "validacion": f"{patents['solicitudes']} solicitudes; "
            f"{patents['fechas_fuera_de_su_hoja']} fechas fuera de su hoja anual",
            "alertas": f"Años incompletos: {', '.join(partial) or 'ninguno'}; sector ausente en "
            "2017–2018",
        })  # fmt: skip
    if sercop := load("sercop/nacional/agregado.json"):
        diagnosis = [p["diagnostico_atipicos"] for p in sercop["paquetes"]]
        amount = sum(Decimal(d["monto_usd"]) for d in diagnosis)
        billions = f"{amount / 10**9:,.0f}".replace(",", ".")
        rows.append({
            "fuente": "Contratación pública nacional (SERCOP)", "unidad": "Procesos y contratos",
            "cobertura": f"{sercop['paquetes'][0]['anio']}–{sercop['paquetes'][-1]['anio']}",
            "validacion": "Última versión por proceso; montos en USD",
            "alertas": f"{sum(d['contratos'] for d in diagnosis)} contratos atípicos "
            f"({billions} mil millones USD publicados); "
            f"{sum(d['razon_entera'] for d in diagnosis)} con razón entera y "
            f"{sum(d['razon_cercana_a_potencia_de_diez'] for d in diagnosis)} cercana a una "
            "potencia de diez (hipótesis no comprobadas)",
        })  # fmt: skip
    return rows


def register(app: typer.Typer) -> None:
    app.command("vigilar-fuentes-remotas")(watch_remote_sources)
    app.command("vigilar-fuentes")(historico_vigilar_fuentes)
    app.command("publicar-calidad")(historico_publicar_calidad)
    app.command("conciliar-cobertura")(historico_conciliar_cobertura)
