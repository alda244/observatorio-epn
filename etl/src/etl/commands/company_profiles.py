"""Company Profiles pilot CLI commands: selection, discovery, capture, extraction.

Cuatro pasos separados, cada uno auditable antes de seguir al siguiente:
1. `seleccionar-piloto-perfiles`: lee Gold, elige N empresas por categoría.
2. `descubrir-dominios-perfiles`: genera candidatos de dominio solo a partir
   de razón social/RUC (nunca un motor de búsqueda) y los clasifica como
   `verificado`/`ambiguo`/`no_encontrado` con evidencia real. Deja
   `dominio_verificado` vacío para que un humano revise solo los casos
   ambiguos o no encontrados.
3. `capturar-perfiles`: captura los dominios verificados automáticamente o
   confirmados a mano en `dominio_verificado`; respeta robots.txt y el
   ritmo por dominio.
4. `extraer-perfiles`: consolida las páginas capturadas en un registro por
   empresa; cualquier campo sin evidencia queda en `null`.
"""

import csv
import json
from pathlib import Path
from typing import Annotated

import typer

from etl import config

CAMPOS_UNIVERSO = ["categoria_referencia", "expediente", "nombre", "ruc_referencia", "ventas"]
CAMPOS_DESCUBRIMIENTO = [
    *CAMPOS_UNIVERSO,
    "dominio_descubierto",
    "estado_descubrimiento",
    "evidencia",
    "dominio_verificado",
]


def historico_seleccionar_piloto_perfiles(
    destino: Annotated[Path, typer.Option()] = config.DATOS
    / "seleccion/perfiles/universo_piloto.csv",
    anio: Annotated[int, typer.Option()] = 2025,
    por_categoria: Annotated[int, typer.Option()] = 10,
) -> None:
    """Selecciona N empresas por categoria_referencia por ventas."""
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
        writer.writerows(rows)
    typer.echo(
        json.dumps(
            {
                "status": "universo_piloto_seleccionado",
                "empresas": len(rows),
                "destino": str(destino),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def historico_descubrir_dominios_perfiles(
    universo: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option()] = config.DATOS
    / "seleccion/perfiles/universo_con_dominios.csv",
) -> None:
    """Descubre y clasifica dominios desde razón social/RUC; nunca un motor de búsqueda."""
    from etl.fuentes.company_profiles import discover_pilot_domains

    with universo.open(encoding="utf-8") as f:
        companies = list(csv.DictReader(f))
    results = discover_pilot_domains(companies)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS_DESCUBRIMIENTO)
        writer.writeheader()
        for row in results:
            writer.writerow(
                {
                    **{k: row.get(k, "") for k in CAMPOS_UNIVERSO},
                    "dominio_descubierto": row.get("dominio") or "",
                    "estado_descubrimiento": row.get("estado"),
                    "evidencia": row.get("evidencia"),
                    "dominio_verificado": "",
                }
            )
    by_status: dict[str, int] = {}
    for row in results:
        by_status[row["estado"]] = by_status.get(row["estado"], 0) + 1
    typer.echo(
        json.dumps(
            {
                "status": "dominios_descubiertos",
                "empresas": len(results),
                "estado_descubrimiento": by_status,
                "destino": str(destino),
                "nota": "revise manualmente solo ambiguo/no_encontrado en dominio_verificado",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def historico_capturar_perfiles(
    dominios: Annotated[
        Path,
        typer.Option(exists=True, dir_okay=False, help="CSV de descubrir-dominios-perfiles"),
    ],
    destino: Annotated[Path, typer.Option()] = config.DATOS / "seleccion/perfiles/capturas",
) -> None:
    """Captura lo ya verificado (automático o confirmado a mano); nunca busca un dominio."""
    from etl.fuentes.company_profiles import VerifiedDomain, capture_pilot

    targets = []
    discovery_meta = {}
    with dominios.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            domain = (row.get("dominio_verificado") or "").strip()
            manual = bool(domain)
            if not domain and row.get("estado_descubrimiento") == "verificado":
                domain = (row.get("dominio_descubierto") or "").strip()
            if not domain:
                continue
            expediente = int(row["expediente"])
            discovery_meta[expediente] = {
                "estado_descubrimiento": "verificado"
                if manual
                else row.get("estado_descubrimiento"),
                "evidencia_descubrimiento": "confirmado_manualmente"
                if manual
                else row.get("evidencia"),
            }
            targets.append(
                VerifiedDomain(
                    expediente=expediente,
                    ruc_referencia=row["ruc_referencia"],
                    nombre=row["nombre"],
                    dominio=domain,
                )
            )
    if not targets:
        raise ValueError(
            "Ningún dominio verificado (automático o manual) en el CSV; "
            "revise descubrir-dominios-perfiles antes de capturar"
        )
    results = capture_pilot(targets, destino)
    for result in results:
        result.update(discovery_meta[result["expediente"]])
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
        {
            **consolidate_profile(
                c["expediente"], c["ruc_referencia"], c["nombre"], c["dominio"], c["paginas"]
            ),
            "estado_descubrimiento": c.get("estado_descubrimiento"),
            "evidencia_descubrimiento": c.get("evidencia_descubrimiento"),
        }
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


def historico_cargar_perfiles(
    perfiles: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
) -> None:
    """Carga (upsert por expediente) en public.perfil_empresa; nunca toca Gold."""
    from sqlalchemy import create_engine, text

    rows = json.loads(perfiles.read_text())
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.begin() as c:
            for row in rows:
                c.execute(
                    text("""
                        INSERT INTO public.perfil_empresa (
                            expediente, ruc_referencia, dominio, estado_descubrimiento,
                            evidencia_descubrimiento, nombre_comercial, nombre_comercial_fuente,
                            logo, logo_fuente, descripcion, descripcion_fuente, mision,
                            mision_fuente, vision, vision_fuente, productos, productos_fuente,
                            servicios, servicios_fuente, ubicacion, ubicacion_fuente, sitio_web,
                            estado_verificacion, content_sha256, paginas_usadas, actualizado_en
                        ) VALUES (
                            :expediente, :ruc_referencia, :dominio, :estado_descubrimiento,
                            :evidencia_descubrimiento, :nombre_comercial, :nombre_comercial_fuente,
                            :logo, :logo_fuente, :descripcion, :descripcion_fuente, :mision,
                            :mision_fuente, :vision, :vision_fuente, :productos, :productos_fuente,
                            :servicios, :servicios_fuente, :ubicacion, :ubicacion_fuente,
                            :sitio_web, :estado_verificacion, :content_sha256,
                            CAST(:paginas_usadas AS jsonb), now()
                        )
                        ON CONFLICT (expediente) DO UPDATE SET
                            ruc_referencia = EXCLUDED.ruc_referencia,
                            dominio = EXCLUDED.dominio,
                            estado_descubrimiento = EXCLUDED.estado_descubrimiento,
                            evidencia_descubrimiento = EXCLUDED.evidencia_descubrimiento,
                            nombre_comercial = EXCLUDED.nombre_comercial,
                            nombre_comercial_fuente = EXCLUDED.nombre_comercial_fuente,
                            logo = EXCLUDED.logo,
                            logo_fuente = EXCLUDED.logo_fuente,
                            descripcion = EXCLUDED.descripcion,
                            descripcion_fuente = EXCLUDED.descripcion_fuente,
                            mision = EXCLUDED.mision,
                            mision_fuente = EXCLUDED.mision_fuente,
                            vision = EXCLUDED.vision,
                            vision_fuente = EXCLUDED.vision_fuente,
                            productos = EXCLUDED.productos,
                            productos_fuente = EXCLUDED.productos_fuente,
                            servicios = EXCLUDED.servicios,
                            servicios_fuente = EXCLUDED.servicios_fuente,
                            ubicacion = EXCLUDED.ubicacion,
                            ubicacion_fuente = EXCLUDED.ubicacion_fuente,
                            sitio_web = EXCLUDED.sitio_web,
                            estado_verificacion = EXCLUDED.estado_verificacion,
                            content_sha256 = EXCLUDED.content_sha256,
                            paginas_usadas = EXCLUDED.paginas_usadas,
                            actualizado_en = now()
                        WHERE public.perfil_empresa.content_sha256 != EXCLUDED.content_sha256
                    """),
                    {
                        **{
                            k: row.get(k)
                            for k in (
                                "expediente",
                                "ruc_referencia",
                                "dominio",
                                "estado_descubrimiento",
                                "evidencia_descubrimiento",
                                "nombre_comercial",
                                "nombre_comercial_fuente",
                                "logo",
                                "logo_fuente",
                                "descripcion",
                                "descripcion_fuente",
                                "mision",
                                "mision_fuente",
                                "vision",
                                "vision_fuente",
                                "productos",
                                "productos_fuente",
                                "servicios",
                                "servicios_fuente",
                                "ubicacion",
                                "ubicacion_fuente",
                                "sitio_web",
                                "estado_verificacion",
                                "content_sha256",
                            )
                        },
                        "paginas_usadas": json.dumps(row.get("paginas_usadas") or []),
                    },
                )
    finally:
        engine.dispose()
    typer.echo(
        json.dumps(
            {"status": "perfiles_cargados", "empresas": len(rows)}, ensure_ascii=False, indent=2
        )
    )


def register(app: typer.Typer) -> None:
    app.command("seleccionar-piloto-perfiles")(historico_seleccionar_piloto_perfiles)
    app.command("descubrir-dominios-perfiles")(historico_descubrir_dominios_perfiles)
    app.command("capturar-perfiles")(historico_capturar_perfiles)
    app.command("extraer-perfiles")(historico_extraer_perfiles)
    app.command("cargar-perfiles")(historico_cargar_perfiles)
