"""Entrada única del ETL.

El flujo vigente de cohorte/Gold vive en `etl historico`. Los comandos iniciales
de ranking, piloto, consolidación y carga se conservan por compatibilidad;
no consumen automáticamente el Gold histórico validado.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Annotated

import typer

from etl import config
from etl.commands.gold import register as register_gold_commands
from etl.common import configurar_registro, log

app = typer.Typer(
    add_completion=False,
    help="ETL del Componente B: cifras de la SCVS y Company Profile de cada empresa.",
)
historico_app = typer.Typer(
    add_completion=False,
    help=(
        "Fuentes 2012-2025 (SCVS, REEM, BCE), cohorte, Gold y preparación relacional. "
        "Los comandos de auditoría/planificación no regeneran los datasets."
    ),
)
register_gold_commands(historico_app)
app.add_typer(historico_app, name="historico")

OpcionAnio = typer.Option(config.ANIO_POR_DEFECTO, "--anio", "-a", help="Año del ejercicio fiscal.")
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


@app.command()
def ranking(anio: int = OpcionAnio) -> None:
    """[Obsoleto] Ranking SCVS: de crudo a plata. `config.ruta_crudo(anio)` apunta a
    `crudo/<año>/`, estructura anterior a la reorganización por fuente (`crudo/scvs/...`);
    usa `etl historico` para el flujo vigente."""
    from etl.pipeline import ranking as paso

    paso.ejecutar(anio)


@app.command()
def financieros(anio: int = OpcionAnio) -> None:
    """[Obsoleto] Estados financieros por ramo: de crudo a plata. Misma ruta `crudo/<año>/`
    desactualizada que `ranking`; usa `etl historico` para el flujo vigente."""
    from etl.pipeline import financials as paso

    paso.ejecutar(anio)


@app.command()
def universo(anio: int = OpcionAnio) -> None:
    """[Obsoleto] Universo, piloto y listas top 50: de plata a oro. `config.ruta_oro(anio)`
    apunta a `oro/<año>/`, que ya no existe (`oro/` solo tiene `historico/`); usa
    `etl historico` para el flujo vigente."""
    from etl.pipeline import universe as paso

    paso.ejecutar(anio)


@app.command()
def urls(
    anio: int = OpcionAnio,
    limite: int | None = typer.Option(
        None, "--limite", "-l", help="Empresas por criterio del piloto en esta corrida."
    ),
) -> None:
    """Busca y verifica la web oficial de las empresas del piloto."""
    from etl.pipeline import urls as paso

    asyncio.run(paso.ejecutar(anio, limite))


@app.command()
def web(
    anio: int = OpcionAnio,
    limite: int | None = typer.Option(None, "--limite", "-l", help="Sitios en esta corrida."),
) -> None:
    """Captura portada y páginas institucionales de las webs verificadas."""
    from etl.pipeline import web as paso

    asyncio.run(paso.ejecutar(anio, limite))


@app.command()
def ficha(anio: int = OpcionAnio) -> None:
    """Arma el Company Profile a partir de lo capturado."""
    from etl.pipeline import profile as paso

    paso.ejecutar(anio)


@app.command()
def consolidar(
    desde: int | None = typer.Option(
        None,
        "--desde",
        help=f"Primer año de la serie; por defecto {config.ANIO_MINIMO_COMPARABLE}.",
    ),
    anio_universo: int | None = typer.Option(
        None,
        "--anio-universo",
        help=f"Año que fija el universo; por defecto {config.ANIO_UNIVERSO} (docs/universo.md).",
    ),
) -> None:
    """Junta todos los años en las tablas que publicará la API."""
    from etl.pipeline import consolidate as paso

    paso.ejecutar(desde, anio_universo)


@app.command()
def bd(
    anio: int | None = typer.Option(
        None, "--anio", "-a", help="Año cuyos documentos capturados se cargan también."
    ),
    url: str | None = typer.Option(
        None,
        "--url",
        help="Conexión postgres local explícita; por defecto deriva del .env raíz.",
    ),
) -> None:
    """Carga atributos, fichas/documentos y referencia sectorial; nunca cifras financieras."""
    from etl.pipeline import load as paso

    verificar(anio)
    paso.ejecutar(anio, url)


@app.command()
def documentar() -> None:
    """Escribe database-contents.md con el contenido real del consolidado."""
    from etl.pipeline import document as paso

    paso.ejecutar()


@app.command()
def verificar(
    anio: int | None = typer.Option(
        None, "--anio", "-a", help="Un solo año; por defecto, todos los que tengan capa plata."
    ),
) -> None:
    """Comprueba que todo lo que produjo el ETL cuadra. Falla si algo no cuadra."""
    from etl.pipeline import verify as paso

    informe = paso.ejecutar(anio)
    if informe.fallas:
        raise typer.Exit(code=1)


@app.command()
def todo(
    anio: int = OpcionAnio,
    limite: int | None = typer.Option(
        None, "--limite", "-l", help="Empresas por tanda en urls y web."
    ),
    con_bd: bool = typer.Option(False, "--con-bd", help="Carga también en PostgreSQL."),
) -> None:
    """Corre el pipeline completo del año."""
    from etl.pipeline import (
        consolidate,
        financials,
        load,
        profile,
        ranking,
        universe,
        urls,
        web,
    )

    ranking.ejecutar(anio)
    try:
        financials.ejecutar(anio)
    except FileNotFoundError as e:
        if con_bd:
            raise
        log.warning("Se omiten los estados financieros: %s", e)
    universe.ejecutar(anio)
    asyncio.run(urls.ejecutar(anio, limite))
    asyncio.run(web.ejecutar(anio, limite))
    profile.ejecutar(anio)
    consolidate.ejecutar()
    verificar(anio)
    if con_bd:
        load.ejecutar(anio)


@historico_app.command("financieros")
def historico_financieros() -> None:
    """Estados financieros SCVS 2012-2025 (todas las cuentas, todos los ramos)."""
    from etl.pipeline.historical import financial_statements as paso

    for resultado in paso.run():
        typer.echo(paso.result_dict(resultado))


@historico_app.command("validar-plata")
def historico_validar_plata() -> None:
    """Audita Parquet financieros existentes y cobertura BI sin regenerar."""
    from etl.pipeline.historical import validation

    result = validation.run()
    typer.echo(json.dumps(result, ensure_ascii=False, default=str, indent=2))
    if result["errors"]:
        raise typer.Exit(1)


@historico_app.command("ranking")
def historico_ranking() -> None:
    """Ranking SCVS 2012-2025."""
    from etl.pipeline.historical import rankings as paso

    for resultado in paso.run():
        typer.echo(paso.result_dict(resultado))


@historico_app.command("seleccionar")
def historico_seleccionar(
    anterior: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    destino: Annotated[Path, typer.Option()] = config.DATOS / "seleccion/cohorte",
) -> None:
    """Adopta BI 2025 tras validar diferencias; referencia anterior desde Git o CSV."""
    from etl.pipeline.historical.selection import select_cohort

    typer.echo(json.dumps(select_cohort(anterior, destino), ensure_ascii=False, indent=2))


@historico_app.command("recuperar-cohorte")
def historico_recuperar_cohorte(
    cohorte: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option(help="Destino fuera de Plata histórico.")],
    plan: Annotated[bool, typer.Option(help="Muestra entradas y espacio sin procesar.")] = False,
) -> None:
    """Recupera todas las columnas por fuente 2012–2025, sin consolidarlas."""
    from etl.pipeline.historical.recovery import extract_history, plan_recovery

    result = plan_recovery(cohorte, destino) if plan else extract_history(cohorte, destino)
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@historico_app.command("auditar-recuperacion")
def historico_auditar_recuperacion(
    recuperacion: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    cohorte: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option()],
) -> None:
    """Audita hashes, claves, cobertura y todas las variables sin generar Gold."""
    from etl.pipeline.historical.audit import audit_recovery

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
    from etl.pipeline.historical.analysis import analyze_variables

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
    from etl.pipeline.historical.consolidation import plan_consolidation

    result = plan_consolidation(recuperacion, auditoria, analisis, destino)
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@historico_app.command("atributos")
def historico_atributos() -> None:
    """bi_ranking, bi_compania, bi_ciiu, bi_segmento, indicadores_sector."""
    from etl.pipeline.historical import attributes as paso

    typer.echo(paso.run())


@historico_app.command("bce")
def historico_bce() -> None:
    """Cuentas nacionales del BCE (6 xlsx), formato largo."""
    from etl.pipeline.historical import bce as paso

    typer.echo(paso.run())


@historico_app.command("reem")
def historico_reem() -> None:
    """Microdatos INEC REEM (empresas 2006-2025, establecimientos 2025), streaming."""
    from etl.pipeline.historical import reem as paso

    typer.echo(paso.run())


@historico_app.command("reem-tabulados")
def historico_reem_tabulados() -> None:
    """Cuadros pre-agregados del INEC REEM (contexto, no sustituye los microdatos)."""
    from etl.pipeline.historical import reem_tabulados as paso

    typer.echo(paso.run())


@historico_app.command("todo")
def historico_todo() -> None:
    """Corre los seis pasos anteriores en orden."""
    from etl.pipeline.historical import (
        attributes,
        bce,
        financial_statements,
        reem,
        reem_tabulados,
    )
    from etl.pipeline.historical import rankings as ranking_hist

    financial_statements.run()
    ranking_hist.run()
    attributes.run()
    bce.run()
    reem.run()
    reem_tabulados.run()


if __name__ == "__main__":
    app()
