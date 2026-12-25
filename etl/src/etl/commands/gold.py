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


_ACTIVE = "(SELECT release_key FROM public.v_gold_release WHERE active)"
FINANCIAL_QUALITY_QUERIES = {
    "empresas_con_ventas_por_anio": f"""
        SELECT anio, count(DISTINCT expediente) FROM public.v_gold_medida_conciliada
        WHERE release_key={_ACTIVE} AND concept='ventas' AND status='reported'
        GROUP BY 1 ORDER BY 1""",
    "empresas_con_anios_intermedios_ausentes": f"""
        WITH y AS (SELECT expediente, min(anio) mn, max(anio) mx, count(DISTINCT anio) n
                   FROM public.v_gold_medida_conciliada
                   WHERE release_key={_ACTIVE} AND concept='ventas' AND status='reported'
                   GROUP BY 1)
        SELECT 'empresas', count(*) FROM y WHERE n < mx - mn + 1
        UNION ALL SELECT 'anios_ausentes', coalesce(sum(mx - mn + 1 - n), 0) FROM y
        WHERE n < mx - mn + 1""",
    "claves_duplicadas": f"""
        SELECT 'claves', count(*) FROM (
            SELECT 1 FROM public.v_gold_medida_conciliada WHERE release_key={_ACTIVE}
            GROUP BY expediente, anio, concept, scope, unit HAVING count(*) > 1) d""",
    "empleados_atipicos_por_anio": f"""
        WITH e AS (SELECT expediente, anio, value_exact::numeric v
                   FROM public.v_gold_medida_conciliada
                   WHERE release_key={_ACTIVE} AND concept='empleados' AND status='reported'
                     AND value_exact IS NOT NULL),
             m AS (SELECT expediente, percentile_cont(0.5) WITHIN GROUP (ORDER BY v) med
                   FROM e GROUP BY 1 HAVING count(*) >= 3)
        SELECT anio, count(*) FROM e JOIN m USING (expediente)
        WHERE m.med > 0 AND (e.v > 20 * greatest(m.med, 1) OR e.v < m.med / 20)
        GROUP BY 1 ORDER BY 1""",
    "resumen_y_estado_difieren": f"""
        SELECT a.concept, count(*) FILTER (WHERE abs(a.value_exact::numeric
                                                   - b.value_exact::numeric) > 1)
        FROM public.v_gold_medida_conciliada a
        JOIN public.v_gold_medida_conciliada b ON b.release_key=a.release_key
            AND b.expediente=a.expediente AND b.anio=a.anio AND b.concept=a.concept
        WHERE a.release_key={_ACTIVE} AND a.status='reported' AND b.status='reported'
          AND ((a.scope='statement_utilidad_neta' AND b.scope='summary_net_result')
            OR (a.scope='statement_costo_ventas_produccion'
                AND b.scope='summary_sales_production_cost'))
        GROUP BY 1""",
    "costo_de_ventas_solo_en_estado_por_anio": f"""
        SELECT a.anio, count(*) FROM public.v_gold_medida_conciliada a
        JOIN public.v_gold_medida_conciliada b ON b.release_key=a.release_key
            AND b.expediente=a.expediente AND b.anio=a.anio AND b.concept=a.concept
            AND b.scope='summary_sales_production_cost'
        WHERE a.release_key={_ACTIVE} AND a.scope='statement_costo_ventas_produccion'
          AND a.status='reported' AND b.status <> 'reported'
        GROUP BY 1 ORDER BY 1""",
    "balances_descuadrados_por_anio": f"""
        WITH p AS (SELECT expediente, anio,
                          max(value_exact::numeric) FILTER (WHERE concept='activo') a,
                          max(value_exact::numeric) FILTER (WHERE concept='pasivo') l,
                          max(value_exact::numeric) FILTER (WHERE concept='patrimonio') e
                   FROM public.v_gold_medida_conciliada
                   WHERE release_key={_ACTIVE} AND scope='statement_total' AND status='reported'
                     AND concept IN ('activo', 'pasivo', 'patrimonio')
                   GROUP BY 1, 2)
        SELECT anio, count(*) FILTER (WHERE abs(a - l - e) > 1),
               count(*) FILTER (WHERE abs(a - l - e) > 1 AND e = 0 AND l > a),
               count(*) FILTER (WHERE e < 0)
        FROM p GROUP BY 1 ORDER BY 1""",
    "indicadores_no_calculables_por_razon": f"""
        SELECT regexp_replace(reason, ':.*', ''), count(*) FROM public.v_gold_indicador
        WHERE release_key={_ACTIVE} AND status <> 'calculated' GROUP BY 1 ORDER BY 2 DESC""",
}


def historico_auditar_calidad_financiera(
    destino: Annotated[Path | None, typer.Option(help="Archivo JSON del resultado")] = None,
) -> None:
    """Audita en solo lectura la calidad financiera histórica del Gold activo; no corrige nada."""
    from sqlalchemy import create_engine, text

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    result: dict = {"status": "calidad_financiera_auditada"}
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.execute(text("SET LOCAL statement_timeout = '600s'"))
            for name, query in FINANCIAL_QUALITY_QUERIES.items():
                rows = connection.execute(text(query)).all()
                result[name] = [[str(v) if v is not None else None for v in r] for r in rows]
    finally:
        engine.dispose()
    result["columnas_balances_descuadrados"] = [
        "anio",
        "descuadrados",
        "patrimonio_cero_con_pasivo_mayor_que_activo",
        "patrimonio_negativo_publicado",
    ]
    text_out = json.dumps(result, ensure_ascii=False, indent=2)
    if destino:
        destino.write_text(text_out + "\n", encoding="utf-8")
    typer.echo(text_out)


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
    app.command("auditar-calidad-financiera")(historico_auditar_calidad_financiera)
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
