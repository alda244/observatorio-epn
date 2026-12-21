"""Reusable Gold CLI commands registered on the existing historical group."""

import json
from pathlib import Path
from typing import Annotated

import typer

from etl import config


def historico_gold(
    recuperacion: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    cohorte: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    auditoria: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    propuesta: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option()] = config.DATOS / "oro/historico",
    plan: Annotated[
        bool, typer.Option(help="Solo entradas, espacio y criterios; no genera Gold.")
    ] = False,
    contexto: Annotated[bool, typer.Option("--contexto/--sin-contexto")] = True,
) -> None:
    """Materializa Gold local aprobado y publica un release validado atómicamente."""
    from etl.procesamiento.gold import materialize_gold, plan_gold

    specification = plan_gold(recuperacion, cohorte, auditoria, propuesta, destino, contexto)
    result = specification if plan else materialize_gold(specification)
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_verificar_gold(
    destino: Annotated[Path, typer.Option(exists=True, file_okay=False)],
) -> None:
    """Verifica el puntero, manifiesto y todos los hashes/conteos del release vigente."""
    from etl.procesamiento.gold import verify_current

    typer.echo(json.dumps(verify_current(destino), ensure_ascii=False, indent=2))


def historico_auditar_semantica_gold(
    destino: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    huella: Annotated[str | None, typer.Option()] = None,
) -> None:
    """Audita valores almacenados, cobertura, alertas y operandos; no regenera Gold."""
    from etl.publicacion.gold_audit import audit_semantics

    typer.echo(json.dumps(audit_semantics(destino, huella), ensure_ascii=False, indent=2))


def historico_plan_integracion_gold(
    destino: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    huella: Annotated[str | None, typer.Option()] = None,
    medicion: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
) -> None:
    """Verifica el contrato relacional y prepara conteos; sin conexiones SQL."""
    from etl.publicacion.gold import integration_plan

    typer.echo(
        json.dumps(integration_plan(destino, huella, medicion), ensure_ascii=False, indent=2)
    )


def historico_probar_integracion_gold() -> None:
    """Fixtures en pg_temp de observatorio_local; siempre rollback, no aplica 0016."""
    from sqlalchemy import create_engine

    from etl.publicacion.gold_probe import probe_gold

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        result = probe_gold(engine)
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_medir_almacenamiento_gold(
    destino: Annotated[Path, typer.Option(exists=True, file_okay=False)],
) -> None:
    """Muestreo acotado en pg_temp y rollback; no aplica 0016 ni carga Gold real."""
    from sqlalchemy import create_engine

    from etl.publicacion.gold_storage import measure_storage

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        result = measure_storage(engine, destino)
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_cargar_gold(
    destino: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    espacio_disponible_bytes: Annotated[
        int, typer.Option(min=1, help="Espacio verificado del volumen PostgreSQL y WAL.")
    ],
    huella: Annotated[
        str | None, typer.Option(help="Por defecto, el puntero Gold sellado.")
    ] = None,
    medicion: Annotated[Path | None, typer.Option(exists=True, dir_okay=False)] = None,
    ruta_capacidad: Annotated[
        Path,
        typer.Option(
            exists=True,
            file_okay=False,
            help="Ruta del filesystem de PGDATA/WAL previamente verificado.",
        ),
    ] = Path("/"),
) -> None:
    """Carga REAL: usar solo después de aprobar y aplicar la migración Gold."""
    from sqlalchemy import create_engine

    from etl.publicacion.gold_load import load_gold
    from etl.publicacion.gold_release import local_fingerprint

    huella = local_fingerprint(destino, huella)

    engine = create_engine(
        config.database_url(),
        connect_args={"connect_timeout": 3, "application_name": "observatorio_gold_copy"},
    )
    try:
        result = load_gold(
            engine,
            destino,
            huella,
            available_bytes=espacio_disponible_bytes,
            measurement=medicion,
            capacity_path=ruta_capacidad,
        )
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_estado_postgres_gold(
    ruta_capacidad: Annotated[Path, typer.Option(exists=True, file_okay=False)] = Path("/"),
    seguir: Annotated[bool, typer.Option()] = False,
    intervalo: Annotated[int, typer.Option(min=1)] = 5,
) -> None:
    """Monitor JSONL de COPY, espacio, esperas y WAL global; no cambia datos."""
    import time

    from sqlalchemy import create_engine

    from etl.publicacion.gold_monitor import database_snapshot

    engine = create_engine(
        config.database_url(),
        connect_args={"connect_timeout": 3, "application_name": "observatorio_gold_monitor"},
    )
    try:
        while True:
            typer.echo(
                json.dumps(
                    database_snapshot(engine, ruta_capacidad), default=str, ensure_ascii=False
                )
            )
            if not seguir:
                break
            time.sleep(intervalo)
    finally:
        engine.dispose()


def historico_verificar_postgres_gold(
    destino: Annotated[Path, typer.Option(exists=True, file_okay=False)],
    huella: Annotated[str | None, typer.Option()] = None,
    completo: Annotated[bool, typer.Option()] = False,
) -> None:
    """Verifica esquema, conteos y linaje; --completo compara todas las filas con Parquet."""
    from sqlalchemy import create_engine

    from etl.publicacion.gold_release import local_fingerprint
    from etl.publicacion.gold_verify import verify_database

    huella = local_fingerprint(destino, huella)
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        result = verify_database(engine, destino, huella, complete=completo)
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_construir_vistas_gold(
    huella: Annotated[str | None, typer.Option()] = None,
    solo_vistas: Annotated[bool, typer.Option()] = False,
    solo_pruebas: Annotated[
        bool, typer.Option(help="Ejecuta únicamente tests dbt con PostgreSQL en solo lectura")
    ] = False,
) -> None:
    """dbt build y tests del único proyecto, fijados al release Gold cargado."""
    from sqlalchemy import create_engine

    from etl.publicacion.gold_dbt import build_views
    from etl.publicacion.gold_release import local_fingerprint

    huella = local_fingerprint(config.ORO / "historico", huella)
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        result = build_views(
            engine, huella, config.ETL.parent, run_only=solo_vistas, tests_only=solo_pruebas
        )
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_activar_gold(
    generacion_esperada: Annotated[int, typer.Option(min=0)],
    actor: Annotated[str, typer.Option()],
    motivo: Annotated[str, typer.Option()],
    destino: Annotated[Path, typer.Option(exists=True, file_okay=False)] = config.ORO / "historico",
    huella: Annotated[str | None, typer.Option()] = None,
) -> None:
    """Activa explícitamente un Gold validado; sin copiar datos ni elegir por fecha."""
    from sqlalchemy import create_engine

    from etl.publicacion.gold_release import activate, local_fingerprint

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        result = activate(
            engine, local_fingerprint(destino, huella), generacion_esperada, actor, motivo
        )
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_preparar_retiro_modelo(
    destino: Annotated[Path, typer.Option()] = Path(".local/model-transition/evidence.json"),
) -> None:
    """Exporta solo metadata legacy exacta; no Gold ni historia financiera."""
    from sqlalchemy import create_engine

    from etl.bd.model_transition_v1 import prepare_evidence

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        result = prepare_evidence(engine, destino)
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_verificar_modelo(
    evidencia: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    digest: Annotated[str, typer.Option()],
) -> None:
    """Comprueba el modelo final, Gold, Airflow y publicaciones preservadas."""
    from sqlalchemy import create_engine

    from etl.publicacion.integrity import verify_model

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        result = verify_model(engine, evidencia, digest)
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_estado_conexiones() -> None:
    """Consulta roles, sesiones, propietarios y metadata Gold sin recorrer sus filas."""
    from sqlalchemy import create_engine

    from etl.bd.status import local_connection_status

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        result = local_connection_status(engine)
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, default=str, ensure_ascii=False, indent=2))


def historico_verificar_proyecciones_gold() -> None:
    """Compara las dos proyecciones con tablas originales; SQL de solo lectura."""
    from sqlalchemy import create_engine, text

    from etl.publicacion.gold_projection import validate_projections

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
            c.execute(text("SET TRANSACTION READ ONLY"))
            c.execute(text("SET LOCAL statement_timeout='20s'"))
            keys = c.scalars(
                text("SELECT release_key FROM public.v_gold_release WHERE active")
            ).all()
            if len(keys) != 1:
                raise ValueError("El release Gold activo está ausente o es ambiguo")
            result = validate_projections(c, keys[0])
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def historico_verificar_consumo() -> None:
    """Verifica el release Gold activo en SQL contra lo que expone la API. Solo lectura."""
    import os

    from dotenv import dotenv_values
    from sqlalchemy import create_engine

    from etl.publicacion.consumption import verify_consumption

    token = os.environ.get("API_PRIVATE_TOKEN") or dotenv_values(config.RAIZ / ".env").get(
        "API_PRIVATE_TOKEN"
    )
    if not token or len(token) < 32:
        raise ValueError("API_PRIVATE_TOKEN requires at least 32 characters")
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        result = verify_consumption(engine, os.getenv("API_BASE_URL", "http://api:8001"), token)
    finally:
        engine.dispose()
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


def register(app: typer.Typer) -> None:
    """Keep one CLI entrypoint and the established command names."""
    app.command("gold")(historico_gold)
    app.command("verificar-gold")(historico_verificar_gold)
    app.command("auditar-semantica-gold")(historico_auditar_semantica_gold)
    app.command("plan-integracion-gold")(historico_plan_integracion_gold)
    app.command("probar-integracion-gold")(historico_probar_integracion_gold)
    app.command("medir-almacenamiento-gold")(historico_medir_almacenamiento_gold)
    app.command("cargar-gold")(historico_cargar_gold)
    app.command("estado-postgres-gold")(historico_estado_postgres_gold)
    app.command("verificar-postgres-gold")(historico_verificar_postgres_gold)
    app.command("construir-vistas-gold")(historico_construir_vistas_gold)
    app.command("activar-gold")(historico_activar_gold)
    app.command("preparar-retiro-modelo")(historico_preparar_retiro_modelo)
    app.command("verificar-modelo")(historico_verificar_modelo)
    app.command("estado-conexiones")(historico_estado_conexiones)
    app.command("verificar-proyecciones-gold")(historico_verificar_proyecciones_gold)
    app.command("verificar-consumo")(historico_verificar_consumo)
