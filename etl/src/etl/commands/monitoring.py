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


def register(app: typer.Typer) -> None:
    app.command("vigilar-fuentes")(historico_vigilar_fuentes)
    app.command("publicar-calidad")(historico_publicar_calidad)
