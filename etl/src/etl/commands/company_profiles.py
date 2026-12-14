"""Company Profiles pilot CLI commands: selection, capture, extraction.

Tres pasos separados, cada uno auditable antes de seguir al siguiente:
1. `seleccionar-piloto-perfiles`: lee Gold, elige 10 empresas por categoría,
   deja `dominio_verificado` vacío para que un humano lo llene -- este
   comando nunca resuelve un dominio por su cuenta.
2. `capturar-perfiles`: lee ese CSV ya completado, captura solo los
   dominios con `dominio_verificado` lleno, respetando robots.txt y el
   ritmo por dominio.
3. `extraer-perfiles`: consolida las páginas capturadas en un registro por
   empresa; cualquier campo sin evidencia queda en `null`.
"""

import csv
import json
from pathlib import Path
from typing import Annotated

import typer

from etl import config

CAMPOS_UNIVERSO = [
    "categoria_referencia",
    "expediente",
    "nombre",
    "ruc_referencia",
    "ventas",
    "dominio_verificado",
]


def historico_seleccionar_piloto_perfiles(
    destino: Annotated[Path, typer.Option()] = config.DATOS
    / "seleccion/perfiles/universo_piloto.csv",
    anio: Annotated[int, typer.Option()] = 2025,
    por_categoria: Annotated[int, typer.Option()] = 10,
) -> None:
    """Selecciona N empresas por categoria_referencia por ventas; deja dominio_verificado vacío."""
    from sqlalchemy import create_engine, text

    from etl.fuentes.company_profiles import select_pilot_universe

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
            c.execute(text("SET TRANSACTION READ ONLY"))
            rows = select_pilot_universe(c, anio=anio, per_category=por_categoria)
    finally:
        engine.dispose()
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS_UNIVERSO)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "dominio_verificado": ""})
    typer.echo(
        json.dumps(
            {
                "status": "universo_piloto_seleccionado",
                "empresas": len(rows),
                "destino": str(destino),
                "nota": "complete dominio_verificado antes de capturar-perfiles",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def historico_capturar_perfiles(
    dominios: Annotated[
        Path,
        typer.Option(
            exists=True, dir_okay=False, help="CSV de seleccionar-piloto-perfiles ya completado"
        ),
    ],
    destino: Annotated[Path, typer.Option()] = config.DATOS / "seleccion/perfiles/capturas",
) -> None:
    """Captura las páginas permitidas de cada dominio verificado; nunca busca un dominio."""
    from etl.fuentes.company_profiles import VerifiedDomain, capture_pilot

    targets = []
    with dominios.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            domain = (row.get("dominio_verificado") or "").strip()
            if not domain:
                continue
            targets.append(
                VerifiedDomain(
                    expediente=int(row["expediente"]),
                    ruc_referencia=row["ruc_referencia"],
                    nombre=row["nombre"],
                    dominio=domain,
                )
            )
    if not targets:
        raise ValueError(
            "Ningún dominio_verificado lleno en el CSV; complete la columna antes de capturar"
        )
    results = capture_pilot(targets, destino)
    destino.mkdir(parents=True, exist_ok=True)
    manifest = destino / "manifiesto.json"
    manifest.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    typer.echo(
        json.dumps(
            {
                "status": "perfiles_capturados",
                "dominios": len(targets),
                "manifiesto": str(manifest),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def historico_extraer_perfiles(
    manifiesto: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option()] = config.DATOS / "seleccion/perfiles/perfiles.json",
) -> None:
    """Consolida las capturas en un registro por empresa; campos sin evidencia quedan en null."""
    from etl.procesamiento.company_profiles import consolidate_profile

    captures = json.loads(manifiesto.read_text())
    profiles = [
        consolidate_profile(
            c["expediente"], c["ruc_referencia"], c["nombre"], c["dominio"], c["paginas"]
        )
        for c in captures
    ]
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(profiles, ensure_ascii=False, indent=2, default=str))
    by_status: dict[str, int] = {}
    for p in profiles:
        by_status[p["estado_verificacion"]] = by_status.get(p["estado_verificacion"], 0) + 1
    typer.echo(
        json.dumps(
            {
                "status": "perfiles_extraidos",
                "empresas": len(profiles),
                "estado_verificacion": by_status,
                "destino": str(destino),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def register(app: typer.Typer) -> None:
    app.command("seleccionar-piloto-perfiles")(historico_seleccionar_piloto_perfiles)
    app.command("capturar-perfiles")(historico_capturar_perfiles)
    app.command("extraer-perfiles")(historico_extraer_perfiles)
