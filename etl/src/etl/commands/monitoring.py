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
        quality_alerts,
        scan_files,
    )

    root = config.DATOS / "crudo"
    destino.mkdir(parents=True, exist_ok=True)
    state_file, report_file = destino / "estado_archivos.json", destino / "ultimo.json"
    previous_state = json.loads(state_file.read_text()) if state_file.is_file() else {}
    previous_report = json.loads(report_file.read_text()) if report_file.is_file() else {}
    first_run = not previous_state
    state, changes = scan_files(root, previous_state)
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


def register(app: typer.Typer) -> None:
    app.command("vigilar-fuentes")(historico_vigilar_fuentes)
