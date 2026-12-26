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
from etl.common import configurar_registro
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
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(target)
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

    loaders = {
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
