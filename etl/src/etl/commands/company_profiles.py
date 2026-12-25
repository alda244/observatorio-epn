"""Selección, cruce por RUC, validación web, captura y carga de perfiles."""

import csv
import hashlib
import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from etl import config

CAMPOS_UNIVERSO = ["categoria_referencia", "expediente", "nombre", "ruc_referencia", "ventas"]
CAMPOS_DESCUBRIMIENTO = [
    *CAMPOS_UNIVERSO,
    "url_historica",
    "intentos",
    "portada",
    "dominio_descubierto",
    "estado_descubrimiento",
    "evidencia",
    "dominio_verificado",
    "nombre_comercial_sri",
    "actividad_economica_sri",
    "estado_contribuyente_sri",
    "establecimientos_sri",
]


def discovery_code_fingerprint() -> str:
    """SHA-256 del código que decide el descubrimiento. Entra en la huella de cada lote para que
    un cambio de reglas nunca reutilice resultados calculados con reglas anteriores."""
    from etl.fuentes import company_profiles as discovery
    from etl.procesamiento import company_profiles as processing

    digest = hashlib.sha256()
    for module in (discovery, processing):
        digest.update(Path(module.__file__).read_bytes())
    return digest.hexdigest()


def retain_artifact(path: Path) -> None:
    """Retain immutable pipeline evidence before replacing a current artifact."""
    if not path.is_file():
        return
    body = path.read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    history = path.parent / "historial" / path.name
    history.mkdir(parents=True, exist_ok=True)
    target = history / digest
    if not target.exists():
        with target.open("xb") as stream:
            stream.write(body)
    if target.read_bytes() != body:
        raise ValueError("Evidencia histórica alterada")
    with (history / "eventos.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(
            json.dumps(
                {
                    "fecha": datetime.now(UTC).isoformat(),
                    "run_id": os.getenv("AIRFLOW_CTX_DAG_RUN_ID"),
                    "sha256": digest,
                }
            )
            + "\n"
        )


def historico_seleccionar_piloto_perfiles(
    destino: Annotated[Path, typer.Option()] = config.DATOS
    / "seleccion/perfiles_corporativos/universo.csv",
    anio: Annotated[int, typer.Option()] = 2025,
    por_categoria: Annotated[int, typer.Option(min=1)] = 14080,
    directorio: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Selecciona N empresas por categoria_referencia por ventas."""
    from sqlalchemy import create_engine, text

    from etl.fuentes.company_profiles import select_pilot_universe

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
            c.execute(text("SET TRANSACTION READ ONLY"))
            rows = select_pilot_universe(c, anio=anio, per_category=por_categoria)
        if directorio:
            from etl.fuentes.company_profiles import load_company_directory

            if len(rows) != 14080 or len({r["ruc_referencia"] for r in rows}) != 14080:
                raise ValueError("Cohorte incompleta o duplicada")
            with engine.begin() as connection:
                load_company_directory(connection, directorio, rows)
    finally:
        engine.dispose()
    destino.parent.mkdir(parents=True, exist_ok=True)
    retain_artifact(destino)
    temp = destino.with_suffix(".tmp")
    with temp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS_UNIVERSO)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(destino)
    retain_artifact(destino)
    typer.echo(
        json.dumps(
            {
                "status": "universo_seleccionado",
                "empresas": len(rows),
                "destino": str(destino),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def historico_descubrir_dominios_perfiles(
    universo: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    fuentes: Annotated[
        list[Path],
        typer.Option(
            exists=True,
            dir_okay=False,
            help="CSV de fuentes. Repetible: la última prevalece sobre las anteriores",
        ),
    ],
    destino: Annotated[Path, typer.Option()] = config.DATOS
    / "seleccion/perfiles_corporativos/universo_con_dominios.csv",
    revalidate_captures: Annotated[
        bool,
        typer.Option("--revalidar-capturas", help="Revisa RUC de las portadas locales, sin red"),
    ] = False,
) -> None:
    """Valida fuentes de dominio documentadas con identidad y nombres publicados por SRI."""
    from sqlalchemy import create_engine, text

    from etl.common import normalizar
    from etl.fuentes.company_profiles import (
        classify_domain_evidence,
        declared_domains,
        discover_pilot_domains,
        domain_sources,
        official_registry_attributes,
        preferred_identity_evidence,
        publish_discovery,
    )
    from etl.procesamiento.company_profiles import (
        automatic_identity_class,
        contradicting_cohort_ruc,
        identity_mechanism,
        page_identity_signals,
    )

    if revalidate_captures:
        import re
        from html import unescape

        with destino.open(encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            fieldnames = reader.fieldnames
            rows = list(reader)
        changed, relabeled, signals_by = [], [], {}
        manifest_file = destino.parent / "capturas" / "manifiesto.json"
        captured = (
            {str(c["expediente"]): c["paginas"] for c in json.loads(manifest_file.read_text())}
            if manifest_file.is_file()
            else {}
        )
        cohort_rucs = {r["ruc_referencia"] for r in rows}
        for row in rows:
            if row["estado_descubrimiento"] != "verificado":
                continue
            # Un RUC de otra empresa de la cohorte en las páginas capturadas, sin el RUC propio,
            # contradice la identidad aunque la portada no lo muestre.
            signals = page_identity_signals(
                row["ruc_referencia"], row["nombre"], captured.get(row["expediente"], [])
            )
            signals_by[row["expediente"]] = signals
            rival = contradicting_cohort_ruc(signals, cohort_rucs)
            if rival:
                row["estado_descubrimiento"] = "ambiguo"
                row["evidencia"] = f"ruc_distinto_en_pagina_capturada:{rival}|" + row["evidencia"]
                changed.append({**row, "estado": "ambiguo", "dominio": row["dominio_descubierto"]})
                continue
            page = json.loads(row["portada"])
            body = Path(page["path"]).read_bytes()
            if hashlib.sha256(body).hexdigest() != page["sha256"]:
                raise ValueError("Captura alterada en revisión de identidad")
            html = re.sub(
                r"(?is)<(script|style)\b.*?</\1>", " ", body.decode("utf-8", errors="replace")
            )
            text_body = unescape(re.sub(r"<[^>]*>", " ", html))
            state, reason = classify_domain_evidence(
                row["nombre"], row["ruc_referencia"], text_body
            )
            if reason.startswith("ruc_distinto_en_pagina:"):
                row["estado_descubrimiento"] = state
                row["evidencia"] = reason + "|" + row["evidencia"]
                changed.append({**row, "estado": state, "dominio": row["dominio_descubierto"]})
                continue
            stronger = preferred_identity_evidence(
                row["evidencia"], body, row.get("nombre_comercial_sri", "")
            )
            if stronger:
                relabeled.append(
                    {
                        "expediente": row["expediente"],
                        "antes": row["evidencia"],
                        "despues": stronger,
                    }
                )
                row["evidencia"] = stronger
                changed.append(
                    {**row, "estado": "verificado", "dominio": row["dominio_descubierto"]}
                )
        shared = Counter(r["dominio_descubierto"] for r in rows if r.get("dominio_descubierto"))
        levels = {}
        for row in rows:
            if row["estado_descubrimiento"] != "verificado":
                continue
            trade = normalizar(row.get("nombre_comercial_sri") or "")
            levels[row["expediente"]] = automatic_identity_class(
                signals_by[row["expediente"]],
                identity_mechanism(row).split(":")[0].removesuffix("_interior"),
                shared[row["dominio_descubierto"]],
                bool(trade and trade not in normalizar(row["nombre"])),
            )[0]
        engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
        try:
            # Se publica todo el descubrimiento vigente: la operación solo escribe las filas que
            # difieren, así que también realinea la base si otro paso la dejó desfasada.
            with engine.begin() as connection:
                publish_discovery(
                    connection,
                    [
                        {
                            **r,
                            "estado": r["estado_descubrimiento"],
                            "dominio": r.get("dominio_descubierto") or None,
                        }
                        for r in rows
                    ],
                )
                connection.execute(
                    text("""
                        UPDATE public.perfil_empresa p
                        SET nivel_identidad = x.nivel
                        FROM jsonb_each_text(cast(:levels AS jsonb)) AS x(expediente, nivel)
                        WHERE p.expediente = x.expediente::bigint
                          AND p.nivel_identidad IS DISTINCT FROM x.nivel
                    """),
                    {"levels": json.dumps(levels)},
                )
                connection.execute(
                    text("""
                        UPDATE public.perfil_empresa SET nivel_identidad = NULL
                        WHERE estado_descubrimiento <> 'verificado' AND nivel_identidad IS NOT NULL
                    """)
                )
            if changed:
                retain_artifact(destino)
                temp = destino.with_suffix(".tmp")
                with temp.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.DictWriter(stream, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(rows)
                temp.replace(destino)
                retain_artifact(destino)
        finally:
            engine.dispose()
        typer.echo(
            json.dumps(
                {
                    "status": "identidad_revisada_sin_red",
                    "cambios": len(changed),
                    "ruc_contradictorio": len(changed) - len(relabeled),
                    "reetiquetadas": len(relabeled),
                    "nivel_identidad": dict(Counter(levels.values()).most_common()),
                    "expedientes": [r["expediente"] for r in changed][:50],
                }
            )
        )
        return

    with universo.open(encoding="utf-8") as f:
        companies = list(csv.DictReader(f))
    references = []
    for source_file in fuentes:
        with source_file.open(encoding="utf-8") as f:
            references.extend(csv.DictReader(f))
    identities = {(c["expediente"], c["ruc_referencia"]) for c in companies}
    # Un dominio compartido con una empresa fuera del lote también es ambiguo para este lote.
    shared_sources = domain_sources(references)
    references = [r for r in references if (r["expediente"], r["ruc_referencia"]) in identities]
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            with connection.begin():
                connection.execute(text("SET TRANSACTION READ ONLY"))
                official = official_registry_attributes(
                    connection, list(dict.fromkeys(c["ruc_referencia"] for c in companies))
                )
    finally:
        engine.dispose()
    for company in companies:
        attributes = official.get(company["ruc_referencia"], {})
        company["nombre_comercial_sri"] = attributes.get("nombre_comercial") or ""
        company["actividad_economica_sri"] = attributes.get("actividad_economica") or ""
        company["estado_contribuyente_sri"] = attributes.get("estado_contribuyente") or ""
        company["establecimientos_sri"] = attributes.get("establecimientos") or 0
    reference_status = {r["ruc_referencia"]: r.get("revision") for r in references}
    declared = declared_domains(companies, config.CRUDO / "reguladores/turismo.xlsx")
    sources = domain_sources(references)
    previous_rows = {}
    if destino.is_file():
        with destino.open(encoding="utf-8") as existing:
            for row in csv.DictReader(existing):
                if row["estado_descubrimiento"] == "verificado" and row.get("portada"):
                    previous_rows[(row["expediente"], row["ruc_referencia"], row["nombre"])] = row
    by_id = {(r["expediente"], r["ruc_referencia"]): r for r in references}
    for company in companies:
        reference = by_id.get((company["expediente"], company["ruc_referencia"]))
        if not reference:
            hints = declared.get(company["ruc_referencia"], {})
            company["rechazo"] = (
                "dominios_declarados|" + json.dumps(hints, sort_keys=True)
                if hints
                else "sin_fuente_documentada"
            )
        elif reference["fuente"].endswith("/catastro-turistico-total") and not any(
            host.removeprefix("www.") in declared.get(company["ruc_referencia"], {})
            for host in sources.get(company["ruc_referencia"], {})
        ):
            company["rechazo"] = "directorio_no_coincidente"
        elif reference["captura_permitida"] != "si":
            company["rechazo"] = "terminos_pendientes_o_restrictivos"
        else:
            company["marca"] = reference["nombre_comercial"]
            cached = previous_rows.get(
                (company["expediente"], company["ruc_referencia"], company["nombre"])
            )
            if cached:
                page = json.loads(cached["portada"])
                if page and Path(page["path"]).is_file():
                    age = datetime.now(UTC) - datetime.fromisoformat(page["fecha_captura"])
                    if 0 <= age.total_seconds() < 86400:
                        company["previo"] = dict(
                            dominio=cached["dominio_descubierto"],
                            estado="verificado",
                            evidencia=cached["evidencia"],
                            portada={**page, "reused": True},
                            intentos=json.loads(cached["intentos"]),
                        )
    historical = {}
    previous = config.ETL / "seed/profiles.csv"
    if previous.is_file():
        with previous.open(encoding="utf-8") as f:
            historical = {row["expediente"]: row["url_oficial"] for row in csv.DictReader(f)}
    for company in companies:
        if company.get("rechazo") == "sin_fuente_documentada" and historical.get(
            company["expediente"]
        ):
            company["rechazo"] = "url_historica_sin_permiso_actual"
    results = []
    cache = destino.parent / "lotes"
    cache.mkdir(parents=True, exist_ok=True)
    for offset in range(0, len(companies), 250):
        batch = companies[offset : offset + 250]
        # La huella solo incluye las fuentes de este lote y los dominios que otras empresas
        # comparten con él. Así un cambio ajeno al lote no invalida su descubrimiento previo.
        batch_rucs = {c["ruc_referencia"] for c in batch}
        batch_sources = {r: d for r, d in sources.items() if r in batch_rucs}
        batch_hosts = {host for hosts in batch_sources.values() for host in hosts}
        batch_shared = {r: d for r, d in shared_sources.items() if batch_hosts & set(d)}
        batch_status = {r: reference_status.get(r) for r in batch_rucs}
        key = json.dumps(
            [discovery_code_fingerprint(), batch, batch_sources, batch_shared, batch_status],
            sort_keys=True,
        ).encode()
        checkpoint = cache / f"{offset}.json"
        digest = hashlib.sha256(key).hexdigest()
        if (
            checkpoint.is_file()
            and 0 <= datetime.now(UTC).timestamp() - checkpoint.stat().st_mtime < 86400
        ):
            cached_batch = json.loads(checkpoint.read_text())
            if cached_batch["digest"] == digest and all(
                not r.get("portada") or Path(r["portada"]["path"]).is_file()
                for r in cached_batch["rows"]
            ):
                results.extend(cached_batch["rows"])
                continue
        discovered = discover_pilot_domains(
            batch, sources, destino.parent / "capturas", shared_sources=shared_sources
        )
        temp = checkpoint.with_suffix(".tmp")
        temp.write_text(json.dumps(dict(digest=digest, rows=discovered)))
        temp.replace(checkpoint)
        results.extend(discovered)
    verified_domains: dict[str, int] = {}
    for row in results:
        if row.get("estado") == "verificado":
            verified_domains[row["dominio"]] = verified_domains.get(row["dominio"], 0) + 1
    for row in results:
        # Una redirección puede llevar a varias empresas al mismo sitio (grupo o matriz).
        if row.get("estado") == "verificado" and verified_domains[row["dominio"]] > 1:
            row["evidencia"] = "dominio_compartido_tras_verificar|" + row["evidencia"]
            row["estado"] = "ambiguo"
            row.pop("portada", None)
    for row in results:
        reason = row["evidencia"]
        if reason in {"terminos_pendientes_o_restrictivos", "bloqueado_por_robots"}:
            row["estado"] = "restringido"
        elif reason.startswith("dominios_declarados|"):
            row["estado"] = (
                "ambiguo" if len(declared[row["ruc_referencia"]]) > 1 else "pendiente_revision"
            )
        elif reason.startswith(("error:", "http_", "url_historica", "robots_no_disponible")):
            row["estado"] = "pendiente_revision"
        elif (
            row.get("estado") == "verificado"
            and reference_status.get(row["ruc_referencia"]) in {"ambiguo", "pendiente_revision"}
            and (
                reference_status[row["ruc_referencia"]] == "ambiguo"
                or not reason.startswith(("ruc_en_pagina|", "razon_social_en_pagina|"))
            )
        ):
            row["estado"] = reference_status[row["ruc_referencia"]]
            row["evidencia"] = "vinculo_no_corroborado|" + reason
    with engine.begin() as connection:
        publish_discovery(connection, results)
    engine.dispose()
    destino.parent.mkdir(parents=True, exist_ok=True)
    temp = destino.with_suffix(".tmp")
    with temp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS_DESCUBRIMIENTO)
        writer.writeheader()
        for row in results:
            writer.writerow(
                {
                    **{k: row.get(k, "") for k in CAMPOS_UNIVERSO},
                    "url_historica": historical.get(row["expediente"], ""),
                    "portada": json.dumps(row.get("portada")),
                    "intentos": json.dumps(row["intentos"], ensure_ascii=False),
                    "dominio_descubierto": row.get("dominio") or "",
                    "estado_descubrimiento": row.get("estado"),
                    "evidencia": row.get("evidencia"),
                    "dominio_verificado": "",
                    "nombre_comercial_sri": row.get("nombre_comercial_sri", ""),
                    "actividad_economica_sri": row.get("actividad_economica_sri", ""),
                    "estado_contribuyente_sri": row.get("estado_contribuyente_sri", ""),
                    "establecimientos_sri": row.get("establecimientos_sri", 0),
                }
            )
    retain_artifact(destino)
    temp.replace(destino)
    retain_artifact(destino)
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
                "nota": "revise manualmente solo ambiguo en dominio_verificado",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def historico_descubrir_sitios_sercop(
    universo: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    semilla: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option()] = config.DATOS
    / "seleccion/perfiles_corporativos/sitios_sercop.csv",
    limite_solicitudes: Annotated[int, typer.Option(min=0, max=5000)] = 300,
    paquetes_json: Annotated[
        bool, typer.Option(help="Leer primero los paquetes JSON anuales de crudo/sercop/json")
    ] = True,
) -> None:
    """Reúne sitios que los proveedores declaran en SERCOP, con caché y reanudación."""
    from etl.fuentes.sercop_websites import (
        SOURCE_FIELDS,
        bulk_declared_urls,
        ensure_json_packages,
        harvest,
        record_bulk,
        source_rows,
        supplier_processes,
    )

    with universo.open(encoding="utf-8") as f:
        companies = list(csv.DictReader(f))
    with semilla.open(encoding="utf-8") as f:
        seed = list(csv.DictReader(f))
    packages = sorted((config.CRUDO / "sercop").glob("releases_????.zip"))
    if not packages:
        raise typer.BadParameter("No hay paquetes OCDS de SERCOP en crudo/sercop")
    processes = supplier_processes(packages, {c["ruc_referencia"] for c in companies})
    cache = destino.with_suffix(".cache.jsonl")
    bulk = {}
    json_packages = (
        ensure_json_packages(
            [int(p.stem.removeprefix("releases_")) for p in packages],
            config.CRUDO / "sercop/json",
        )
        if paquetes_json
        else []
    )
    if paquetes_json and json_packages:
        found = bulk_declared_urls(json_packages, {c["ruc_referencia"] for c in companies})
        bulk = {
            "paquetes_json": [p.name for p in json_packages],
            "empresas_con_url_masiva": len(found),
            "filas_nuevas_cache": record_bulk(found, cache),
        }
    # La API por proceso publica los mismos registros que los paquetes JSON anuales (268 de 269
    # consultas coincidieron). Con todos los años presentes solo agrega tiempo y llamadas.
    covered = bool(json_packages) and {p.stem for p in packages} <= {p.stem for p in json_packages}
    summary = harvest(processes, cache, max_requests=0 if covered else limite_solicitudes)
    if covered:
        summary |= {"empresas_pendientes": 0, "api_por_proceso": "omitida_por_paquetes_json"}
        summary["detenido_por"] = None
    rows = source_rows(companies, cache, seed)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temp = destino.with_suffix(".tmp")
    with temp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SOURCE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    retain_artifact(destino)
    temp.replace(destino)
    retain_artifact(destino)
    typer.echo(
        json.dumps(
            {
                "status": "sitios_sercop_reunidos",
                "empresas_con_proceso": len(processes),
                "fuentes_nuevas": len(rows),
                **bulk,
                "destino": str(destino),
                **summary,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def historico_descubrir_sitios_exportadores(
    universo: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    semilla: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option()] = config.DATOS
    / "seleccion/perfiles_corporativos/sitios_exportadores.csv",
    forzar: Annotated[
        bool, typer.Option(help="Descarga de nuevo aunque haya un listado reciente")
    ] = False,
) -> None:
    """Reúne sitios que las empresas registraron en el Directorio de Exportadores de ProEcuador."""
    from etl.fuentes.exporter_directory import download_directory, source_rows
    from etl.fuentes.sercop_websites import SOURCE_FIELDS

    with universo.open(encoding="utf-8") as f:
        companies = list(csv.DictReader(f))
    with semilla.open(encoding="utf-8") as f:
        seed = list(csv.DictReader(f))
    directory = download_directory(config.CRUDO / "proecuador", force=forzar)
    rows = source_rows(companies, directory, seed)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temp = destino.with_suffix(".tmp")
    with temp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SOURCE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    retain_artifact(destino)
    temp.replace(destino)
    retain_artifact(destino)
    listed = json.loads(directory.read_text(encoding="utf-8"))["filas"]
    cohort = {c["ruc_referencia"] for c in companies}
    typer.echo(
        json.dumps(
            {
                "status": "sitios_exportadores_reunidos",
                "listado": directory.name,
                "empresas_listadas": len({r["ruc"] for r in listed}),
                "empresas_de_la_cohorte": len({r["ruc"] for r in listed} & cohort),
                "fuentes_nuevas": len(rows),
                "destino": str(destino),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _load_run(folder: Path) -> dict:
    from etl.procesamiento.company_profiles import run_snapshot

    with (folder / "universo_con_dominios.csv").open(encoding="utf-8") as stream:
        discovery = list(csv.DictReader(stream))
    manifest = json.loads((folder / "capturas/manifiesto.json").read_text(encoding="utf-8"))
    profiles_file = folder / "perfiles_publicados.json"
    profiles = json.loads(
        (profiles_file if profiles_file.is_file() else folder / "perfiles.json").read_text()
    )
    return run_snapshot(discovery, manifest, profiles)


def _recorded(folder: Path | None) -> dict | None:
    if folder is None:
        return None
    responses = {}
    for meta in folder.glob("*.json"):
        data = json.loads(meta.read_text(encoding="utf-8"))
        answer = data.get("respuesta")
        responses[data["url"]] = (
            (answer["estado"], answer["sha256"]) if answer else ("error", data["error"]["causa"])
        )
    return responses


def historico_comparar_descubrimiento(
    a: Annotated[Path, typer.Option(exists=True, dir_okay=False, help="CSV de descubrimiento A")],
    b: Annotated[Path, typer.Option(exists=True, dir_okay=False, help="CSV de descubrimiento B")],
    destino: Annotated[Path | None, typer.Option(help="Archivo JSON del resultado")] = None,
) -> None:
    """Compara dos CSV de descubrimiento (actual o de `historial/`) por expediente y RUC."""
    from etl.procesamiento.company_profiles import discovery_diff

    def load(path: Path) -> list[dict]:
        with path.open(encoding="utf-8") as stream:
            return list(csv.DictReader(stream))

    result = discovery_diff(load(a), load(b))
    result["entradas"] = {
        "a": {"ruta": str(a), "sha256": hashlib.sha256(a.read_bytes()).hexdigest()},
        "b": {"ruta": str(b), "sha256": hashlib.sha256(b.read_bytes()).hexdigest()},
    }
    text_out = json.dumps(result, ensure_ascii=False, indent=2)
    if destino:
        destino.write_text(text_out + "\n", encoding="utf-8")
    typer.echo(text_out)


def historico_comparar_corridas_perfiles(
    a: Annotated[
        Path, typer.Option(exists=True, file_okay=False, help="Directorio de la corrida A")
    ],
    b: Annotated[
        Path, typer.Option(exists=True, file_okay=False, help="Directorio de la corrida B")
    ],
    respuestas_a: Annotated[Path | None, typer.Option(exists=True, file_okay=False)] = None,
    respuestas_b: Annotated[Path | None, typer.Option(exists=True, file_okay=False)] = None,
    destino: Annotated[Path | None, typer.Option(help="Archivo JSON del resultado")] = None,
) -> None:
    """Compara dos corridas por RUC y separa variación externa de error interno."""
    from etl.procesamiento.company_profiles import compare_runs

    result = compare_runs(
        _load_run(a), _load_run(b), _recorded(respuestas_a), _recorded(respuestas_b)
    )
    result["entradas"] = {"a": str(a), "b": str(b)}
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if destino:
        destino.write_text(text, encoding="utf-8")
    typer.echo(text)
    if not result["identicas"] and result["por_origen"].get("interna"):
        raise typer.Exit(code=1)


def historico_capturar_perfiles(
    dominios: Annotated[
        Path,
        typer.Option(exists=True, dir_okay=False, help="CSV de descubrir-dominios-perfiles"),
    ],
    destino: Annotated[Path, typer.Option()] = config.DATOS / "seleccion/perfiles/capturas",
    reuse_partial: Annotated[
        bool,
        typer.Option(
            "--reutilizar-parciales", help="Usa capturas locales válidas sin nuevas solicitudes"
        ),
    ] = False,
) -> None:
    """Captura lo ya verificado (automático o confirmado a mano); nunca busca un dominio."""
    from etl.fuentes.company_profiles import CRAWL_STRATEGY, VerifiedDomain, capture_pilot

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
                    portada=None if manual else json.loads(row.get("portada") or "null"),
                )
            )
    if not targets:
        raise ValueError(
            "Ningún dominio verificado (automático o manual) en el CSV; "
            "revise descubrir-dominios-perfiles antes de capturar"
        )
    manifest = destino / "manifiesto.json"
    reusable = {}
    if manifest.exists():
        for previous in json.loads(manifest.read_text()):
            if previous.get("estrategia") != CRAWL_STRATEGY:
                continue  # capturas hechas con otra estrategia de rastreo no se reutilizan
            pages = previous["paginas"]
            if reuse_partial:
                pages = [p for p in pages if p.get("status") == 200 and p.get("path")]
            if not pages or not all(
                page.get("status") == 200
                and page.get("path")
                and Path(page["path"]).is_file()
                and page.get("fecha_captura")
                and page.get("sha256")
                and 0
                <= (
                    datetime.now(UTC) - datetime.fromisoformat(page["fecha_captura"])
                ).total_seconds()
                < 86400
                and hashlib.sha256(Path(page["path"]).read_bytes()).hexdigest() == page["sha256"]
                for page in pages
            ):
                continue
            reusable[previous["expediente"]] = previous
    pending = []
    results = []
    for target in targets:
        cached = reusable.get(target.expediente)
        if (
            cached
            and target.portada
            and cached["ruc_referencia"] == target.ruc_referencia
            and cached["dominio"] == target.dominio
            and cached["paginas"][0]["sha256"] == target.portada["sha256"]
        ):
            results.append(cached)
        else:
            if reuse_partial:
                raise ValueError("Falta captura local válida para " + str(target.expediente))
            pending.append(target)
    results.extend(capture_pilot(pending, destino))
    results.sort(key=lambda r: r["expediente"])
    for result in results:
        result.update(discovery_meta[result["expediente"]])
    destino.mkdir(parents=True, exist_ok=True)
    temp = manifest.with_suffix(".tmp")
    temp.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    retain_artifact(manifest)
    temp.replace(manifest)
    retain_artifact(manifest)
    from etl.procesamiento.company_profiles import capture_errors

    ledger = capture_errors(results)
    errors_file = destino / "errores_de_captura.jsonl"
    errors_temp = errors_file.with_suffix(".tmp")
    errors_temp.write_text(
        "".join(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n" for e in ledger["filas"]),
        encoding="utf-8",
    )
    errors_temp.replace(errors_file)
    typer.echo(
        json.dumps(
            {
                "status": "perfiles_capturados",
                "dominios": len(targets),
                "reutilizados": len(targets) - len(pending),
                "manifiesto": str(manifest),
                "errores_de_captura": {k: v for k, v in ledger.items() if k != "filas"},
                "registro_de_errores": str(errors_file),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def extract_profiles(captures: list[dict], discovery_rows: list[dict] | None) -> list[dict]:
    """Un perfil por captura cuya identidad sigue verificada en el descubrimiento vigente."""
    from etl.procesamiento.company_profiles import consolidate_profile

    current = {r["expediente"]: r for r in discovery_rows or []}

    def discovery(capture: dict) -> tuple[str | None, str | None]:
        row = current.get(str(capture["expediente"]))
        if row is None:
            return capture.get("estado_descubrimiento"), capture.get("evidencia_descubrimiento")
        if row.get("dominio_descubierto") != capture["dominio"]:
            return None, None
        return row["estado_descubrimiento"], row["evidencia"]

    profiles = []
    for c in captures:
        state, evidence = discovery(c)
        if state != "verificado" or not any(
            page.get("path") and page.get("status") == 200 for page in c["paginas"]
        ):
            continue
        profiles.append(
            {
                **consolidate_profile(
                    c["expediente"], c["ruc_referencia"], c["nombre"], c["dominio"], c["paginas"]
                ),
                "estado_descubrimiento": state,
                "evidencia_descubrimiento": evidence,
            }
        )
    return profiles


def historico_extraer_perfiles(
    manifiesto: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    destino: Annotated[Path, typer.Option()] = config.DATOS / "seleccion/perfiles/perfiles.json",
) -> None:
    """Consolida las capturas en un registro por empresa; campos sin evidencia quedan en null."""
    captures = json.loads(manifiesto.read_text())
    # El estado y la evidencia vigentes son los del descubrimiento, no los copiados en el
    # manifiesto al capturar: una revisión posterior pudo reetiquetar o descartar una identidad.
    discovery_file = manifiesto.parent.parent / "universo_con_dominios.csv"
    discovery_rows = None
    if discovery_file.is_file():
        with discovery_file.open(encoding="utf-8") as stream:
            discovery_rows = list(csv.DictReader(stream))
    profiles = extract_profiles(captures, discovery_rows)
    destino.parent.mkdir(parents=True, exist_ok=True)
    retain_artifact(destino)
    temp = destino.with_suffix(".tmp")
    temp.write_text(json.dumps(profiles, ensure_ascii=False, indent=2, default=str))
    temp.replace(destino)
    retain_artifact(destino)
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


def load_profiles(connection, rows: list[dict]) -> list[dict]:
    """Upsert por expediente en public.perfil_empresa dentro de la conexión recibida.

    Solo escribe cuando cambia el contenido o la empresa no estaba verificada, de modo que
    aplicar dos veces las mismas filas deja la tabla igual. Devuelve las filas publicadas."""
    from sqlalchemy import text

    from etl.procesamiento.company_profiles import PROFILE_FIELDS, merge_previous_profile

    if not rows or any(
        not row["paginas_usadas"] or row.get("estado_descubrimiento") != "verificado"
        for row in rows
    ):
        raise ValueError("Captura sin evidencia publicable")
    content_columns = [col for name in PROFILE_FIELDS for col in (name, f"{name}_fuente")]
    parameters = [
        "expediente",
        "ruc_referencia",
        "dominio",
        "estado_descubrimiento",
        "evidencia_descubrimiento",
        "sitio_web",
        "estado_verificacion",
        "content_sha256",
        *content_columns,
    ]
    upsert = f"""
        INSERT INTO public.perfil_empresa ({", ".join(parameters)}, paginas_usadas, actualizado_en)
        VALUES ({", ".join(":" + name for name in parameters)},
                CAST(:paginas_usadas AS jsonb), now())
        ON CONFLICT (expediente) DO UPDATE SET
            {", ".join(f"{name} = EXCLUDED.{name}" for name in parameters[1:])},
            paginas_usadas = EXCLUDED.paginas_usadas,
            capturado_en = now(), actualizado_en = now()
        WHERE public.perfil_empresa.content_sha256 != EXCLUDED.content_sha256
           OR public.perfil_empresa.estado_descubrimiento <> 'verificado'
    """
    published = []
    for row in rows:
        previous = (
            connection.execute(
                text("SELECT * FROM public.perfil_empresa WHERE expediente=:expediente FOR UPDATE"),
                {"expediente": row["expediente"]},
            )
            .mappings()
            .one_or_none()
        )
        row = merge_previous_profile(row, dict(previous) if previous else None)
        published.append(row)
        connection.execute(
            text(upsert),
            {
                **{k: row.get(k) for k in parameters},
                "paginas_usadas": json.dumps(row.get("paginas_usadas") or []),
            },
        )
    return published


def historico_cargar_perfiles(
    perfiles: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
) -> None:
    """Carga (upsert por expediente) en public.perfil_empresa; nunca toca Gold."""
    from sqlalchemy import create_engine

    rows = json.loads(perfiles.read_text())
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.begin() as connection:
            published = load_profiles(connection, rows)
    finally:
        engine.dispose()
    artifact = perfiles.with_name("perfiles_publicados.json")
    retain_artifact(artifact)
    temp = artifact.with_suffix(".tmp")
    temp.write_text(json.dumps(published, ensure_ascii=False, indent=2, default=str))
    temp.replace(artifact)
    retain_artifact(artifact)
    typer.echo(
        json.dumps(
            {"status": "perfiles_cargados", "empresas": len(rows)}, ensure_ascii=False, indent=2
        )
    )


def historico_evaluar_perfiles(
    dominios: Annotated[Path, typer.Option(exists=True, dir_okay=False)] = config.DATOS
    / "seleccion/perfiles_corporativos/universo_con_dominios.csv",
    manifiesto: Annotated[Path, typer.Option(exists=True, dir_okay=False)] = config.DATOS
    / "seleccion/perfiles_corporativos/capturas/manifiesto.json",
    perfiles: Annotated[Path, typer.Option(exists=True, dir_okay=False)] = config.DATOS
    / "seleccion/perfiles_corporativos/perfiles.json",
    destino: Annotated[Path, typer.Option()] = config.DATOS
    / "seleccion/perfiles_corporativos/evaluacion_calidad.json",
    muestra: Annotated[
        int, typer.Option(min=0, help="Tamaño de la muestra de identidad. 0 no la genera")
    ] = 0,
    semilla: Annotated[str, typer.Option(help="Semilla de la muestra reproducible")] = (
        "observatorio-epn-2026"
    ),
    anotaciones: Annotated[
        Path | None,
        typer.Option(exists=True, dir_okay=False, help="CSV con revisor y veredicto por caso"),
    ] = None,
) -> None:
    """Mide cobertura, evidencia de identidad, rechazos y campos sin inferir precisión."""
    from sqlalchemy import create_engine, text

    from etl.common import normalizar
    from etl.procesamiento.company_profiles import (
        automatic_identity_class,
        capture_errors,
        coverage_audit,
        declared_by,
        evaluate_quality,
        identity_corroboration,
        identity_levels,
        identity_mechanism,
        identity_sample,
        review_sheet_html,
        score_identity_annotations,
        semantic_audit,
    )

    with dominios.open(encoding="utf-8") as stream:
        discovery_rows = list(csv.DictReader(stream))
    result = evaluate_quality(
        discovery_rows,
        json.loads(manifiesto.read_text(encoding="utf-8")),
        json.loads(perfiles.read_text(encoding="utf-8")),
    )
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            divisions = {
                str(r[0]): (r[1] or "sin_ciiu")[:3]
                for r in connection.execute(
                    text("SELECT expediente, ciiu FROM public.v_ficha_empresa")
                )
            }
    finally:
        engine.dispose()
    result |= coverage_audit(discovery_rows, divisions)
    result["errores_de_captura"] = {
        k: v
        for k, v in capture_errors(json.loads(manifiesto.read_text(encoding="utf-8"))).items()
        if k != "filas"
    }
    result["calidad_semantica"] = semantic_audit(json.loads(perfiles.read_text(encoding="utf-8")))
    result["corroboracion_identidad"] = identity_corroboration(
        discovery_rows, json.loads(manifiesto.read_text(encoding="utf-8"))
    )
    if muestra:
        capture_list = json.loads(manifiesto.read_text(encoding="utf-8"))
        captures = {str(c["expediente"]): c for c in capture_list}
        levels = identity_levels(discovery_rows, capture_list)
        sample = identity_sample(discovery_rows, size=muestra, seed=semilla, levels=levels)
        sample_file = destino.with_name("muestra_identidad.csv")
        retain_artifact(sample_file)
        by_domain: dict[str, int] = {}
        for row in discovery_rows:
            if row.get("dominio_descubierto"):
                by_domain[row["dominio_descubierto"]] = (
                    by_domain.get(row["dominio_descubierto"], 0) + 1
                )
        mechanisms = {
            "ruc": "RUC en la página",
            "razon_social": "razón social completa en la página",
            "nombre_comercial_sri": "nombre comercial del SRI en la página",
            "nombre_comercial": "nombre comercial en la página",
            "marca_documentada": "marca documentada en la página",
            "todos_los_tokens": "todas las palabras distintivas y la página se nombra con ellas",
            "nombre_distintivo_en_titulo": "nombre distintivo en el título o dominio",
        }
        columns = [
            "expediente", "ruc_referencia", "razon_social", "nombre_comercial_sri",
            "categoria_referencia", "dominio", "enlace_del_sitio", "como_se_acepto",
            "nivel_de_evidencia", "enlace_de_la_fuente", "paginas_para_revisar",
            "ruc_visible_en_paginas", "razon_social_visible_en_paginas", "otros_ruc_en_paginas",
            "se_nombra_a_si_misma", "empresas_con_el_mismo_dominio",
            "marca_distinta_de_la_razon_social", "fuente_del_dominio", "clasificacion_automatica",
            "motivo_clasificacion", "estrato", "tamano_del_estrato", "casos_en_la_muestra",
            "probabilidad_de_seleccion", "peso", "poblacion_verificada", "semilla",
            "revisor", "veredicto", "observacion",
        ]  # fmt: skip
        population = sum(1 for r in discovery_rows if r["estado_descubrimiento"] == "verificado")
        with sample_file.with_suffix(".tmp").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            for row in sample:
                signals = levels[str(row["expediente"])]
                pages = captures.get(str(row["expediente"]), {}).get("paginas", [])
                trade = normalizar(row.get("nombre_comercial_sri") or "")
                mechanism = identity_mechanism(row)
                where = " (página interior)" if mechanism.endswith("interior") else ""
                source = row["evidencia"].split("|", 1)[1] if "|" in row["evidencia"] else ""
                brand_differs = bool(trade and trade not in normalizar(row["nombre"]))
                shared = by_domain.get(row.get("dominio_descubierto"), 0)
                auto_class, auto_reason = automatic_identity_class(
                    signals,
                    mechanism.split(":")[0].removesuffix("_interior"),
                    shared,
                    brand_differs,
                )
                writer.writerow(
                    {
                        "expediente": row["expediente"],
                        "ruc_referencia": row["ruc_referencia"],
                        "razon_social": row["nombre"],
                        "nombre_comercial_sri": row.get("nombre_comercial_sri", ""),
                        "categoria_referencia": row.get("categoria_referencia", ""),
                        "dominio": row.get("dominio_descubierto", ""),
                        "enlace_del_sitio": f"https://{row.get('dominio_descubierto', '')}/",
                        "como_se_acepto": mechanisms.get(mechanism.split(":")[0], mechanism)
                        + where,
                        "nivel_de_evidencia": signals["nivel"],
                        "enlace_de_la_fuente": source,
                        "paginas_para_revisar": " ; ".join(
                            p["url"] for p in pages if p.get("status") == 200
                        )[:600],
                        "ruc_visible_en_paginas": "si" if signals["ruc_en_paginas"] else "no",
                        "razon_social_visible_en_paginas": (
                            "si" if signals["razon_social_en_paginas"] else "no"
                        ),
                        "otros_ruc_en_paginas": ";".join(signals["otros_ruc_en_paginas"]),
                        "se_nombra_a_si_misma": "si" if signals["se_nombra_a_si_misma"] else "no",
                        "empresas_con_el_mismo_dominio": by_domain.get(
                            row.get("dominio_descubierto"), 0
                        ),
                        "marca_distinta_de_la_razon_social": (
                            "si" if trade and trade not in normalizar(row["nombre"]) else "no"
                        ),
                        "fuente_del_dominio": declared_by(source),
                        "clasificacion_automatica": auto_class,
                        "motivo_clasificacion": auto_reason,
                        "estrato": row["estrato"],
                        "tamano_del_estrato": row["tamano_del_estrato"],
                        "casos_en_la_muestra": row["casos_en_la_muestra"],
                        "probabilidad_de_seleccion": row["probabilidad_de_seleccion"],
                        "peso": row["peso"],
                        "poblacion_verificada": population,
                        "semilla": semilla,
                    }
                )
        sample_file.with_suffix(".tmp").replace(sample_file)
        retain_artifact(sample_file)
        with sample_file.open(encoding="utf-8") as stream:
            sheet = review_sheet_html(
                list(csv.DictReader(stream)), seed=semilla, population=population
            )
        sample_file.with_suffix(".html").write_text(sheet, encoding="utf-8")
        result["muestra_identidad"] = {
            "archivo": str(sample_file),
            "semilla": semilla,
            "casos": len(sample),
            "estratos": len({r["estrato"] for r in sample}),
        }
        if anotaciones:
            # Se puntúa la muestra tal como se anotó (con sus estratos y tamaños), no una muestra
            # regenerada con los datos del momento.
            with anotaciones.open(encoding="utf-8") as stream:
                annotated = list(csv.DictReader(stream))
            frozen = [r for r in annotated if r.get("estrato") and r.get("tamano_del_estrato")]
            result["muestra_identidad"]["puntuacion"] = score_identity_annotations(
                frozen or sample, annotated
            )
    result["entradas"] = {
        str(path): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (dominios, manifiesto, perfiles)
    }
    destino.parent.mkdir(parents=True, exist_ok=True)
    retain_artifact(destino)
    temp = destino.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(destino)
    retain_artifact(destino)
    typer.echo(
        json.dumps({"status": "evaluacion_perfiles", **result}, ensure_ascii=False, indent=2)
    )


TABLE_DIGEST_SQL = """
    SELECT count(*), count(DISTINCT ruc_referencia),
           md5(string_agg(concat_ws('|', expediente, ruc_referencia, estado_descubrimiento,
                                    dominio, evidencia_descubrimiento, estado_verificacion,
                                    content_sha256, nivel_identidad), E'\n' ORDER BY expediente))
    FROM public.perfil_empresa
"""


def historico_verificar_idempotencia_perfiles(
    dominios: Annotated[Path, typer.Option(exists=True, dir_okay=False)] = config.DATOS
    / "seleccion/perfiles_corporativos/universo_con_dominios.csv",
    manifiesto: Annotated[Path, typer.Option(exists=True, dir_okay=False)] = config.DATOS
    / "seleccion/perfiles_corporativos/capturas/manifiesto.json",
    destino: Annotated[Path | None, typer.Option(help="Archivo JSON del resultado")] = None,
) -> None:
    """Repite dos veces extracción, publicación y carga con capturas congeladas, en una sola
    transacción que siempre se revierte, y compara huellas, claves y duplicados."""
    from sqlalchemy import create_engine, text

    from etl.fuentes.company_profiles import publish_discovery

    with dominios.open(encoding="utf-8") as stream:
        discovery_rows = list(csv.DictReader(stream))
    captures = json.loads(manifiesto.read_text(encoding="utf-8"))

    def digest(value) -> str:
        return hashlib.sha256(
            json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()
        ).hexdigest()

    first, second = (extract_profiles(captures, discovery_rows) for _ in range(2))
    published_rows = [
        {**r, "estado": r["estado_descubrimiento"], "dominio": r.get("dominio_descubierto") or None}
        for r in discovery_rows
    ]
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    snapshots = []
    try:
        with engine.connect() as connection:
            before = tuple(connection.execute(text(TABLE_DIGEST_SQL)).one())
            connection.rollback()
            transaction = connection.begin()
            try:
                for profiles in (first, second):
                    publish_discovery(connection, published_rows)
                    load_profiles(connection, profiles)
                    snapshots.append(tuple(connection.execute(text(TABLE_DIGEST_SQL)).one()))
            finally:
                transaction.rollback()
        with engine.connect() as connection:
            after_rollback = tuple(connection.execute(text(TABLE_DIGEST_SQL)).one())
    finally:
        engine.dispose()
    result = {
        "status": "idempotencia_verificada",
        "entradas": {
            str(dominios): hashlib.sha256(dominios.read_bytes()).hexdigest(),
            str(manifiesto): hashlib.sha256(manifiesto.read_bytes()).hexdigest(),
        },
        "extraccion": {
            "perfiles": len(first),
            "identica_entre_repeticiones": digest(first) == digest(second),
            "sha256": digest(first),
        },
        "base": {
            "filas_y_ruc_distintos_antes": list(before[:2]),
            "repeticiones": [list(s[:2]) + [s[2]] for s in snapshots],
            "identica_entre_repeticiones": snapshots[0] == snapshots[1],
            "reproduce_el_estado_persistido": snapshots[0] == before,
            "sin_duplicados": all(s[0] == s[1] for s in snapshots),
            "revertida_sin_cambios": after_rollback == before,
        },
    }
    result["idempotente"] = (
        result["extraccion"]["identica_entre_repeticiones"]
        and result["base"]["identica_entre_repeticiones"]
        and result["base"]["sin_duplicados"]
        and result["base"]["revertida_sin_cambios"]
    )
    text_out = json.dumps(result, ensure_ascii=False, indent=2)
    if destino:
        destino.write_text(text_out + "\n", encoding="utf-8")
    typer.echo(text_out)
    if not result["idempotente"]:
        raise typer.Exit(code=1)


def historico_auditar_fuentes_empresa(
    destino: Annotated[Path | None, typer.Option(help="Archivo JSON del resultado")] = None,
) -> None:
    """Cuántas empresas de la cohorte tienen información aprovechable de cada fuente.

    Solo lectura. Las fuentes agregadas (INEC, BCE, ARCOTEL, SEPS, Superbancos) se informan
    como contexto sectorial o nacional: no se vinculan a empresas individuales."""
    import re
    from zipfile import ZipFile

    from sqlalchemy import create_engine, text

    release = "(SELECT release_key FROM public.v_gold_release WHERE active)"
    queries = {
        "cohorte": "SELECT count(*) FROM public.v_ficha_empresa",
        "scvs_cifras_reportadas": f"""SELECT count(DISTINCT expediente)
            FROM public.v_gold_medida_conciliada
            WHERE release_key={release} AND status='reported'""",
        # Panel común: alguna cifra reportada en los 14 ejercicios (no exige ventas). Las dos
        # siguientes exigen ventas reportadas (incluido 0) o positivas en cada ejercicio.
        "scvs_panel_comun_14_ejercicios": f"""SELECT count(*) FROM (
            SELECT expediente FROM public.v_gold_medida_conciliada
            WHERE release_key={release} AND status='reported'
            GROUP BY expediente HAVING count(DISTINCT anio)=14) x""",
        "scvs_ventas_en_14_ejercicios": f"""SELECT count(*) FROM (
            SELECT expediente FROM public.v_gold_medida_conciliada
            WHERE release_key={release} AND status='reported' AND concept='ventas'
              AND scope='sales_revenue'
            GROUP BY expediente HAVING count(DISTINCT anio)=14) x""",
        "scvs_ventas_positivas_en_14_ejercicios": f"""SELECT count(*) FROM (
            SELECT expediente FROM public.v_gold_medida_conciliada
            WHERE release_key={release} AND status='reported' AND concept='ventas'
              AND scope='sales_revenue' AND value_exact::numeric > 0
            GROUP BY expediente HAVING count(DISTINCT anio)=14) x""",
        "indicadores_calculados": f"""SELECT count(DISTINCT expediente)
            FROM public.v_gold_indicador WHERE release_key={release} AND status='calculated'""",
        "scvs_directorio_contacto": """SELECT count(DISTINCT expediente)
            FROM public.registro_empresa_fuente WHERE fuente='scvs'""",
        "sri_catastro": """SELECT count(DISTINCT expediente)
            FROM public.registro_empresa_fuente WHERE fuente='sri'""",
        "sri_establecimientos_abiertos": """SELECT count(DISTINCT expediente)
            FROM public.registro_empresa_fuente WHERE fuente='sri' AND datos->>'estado'='ABI'""",
        "sercop_adjudicaciones": """SELECT count(DISTINCT expediente)
            FROM public.registro_empresa_fuente WHERE fuente='sercop'""",
        "sitio_web_verificado": """SELECT count(*) FROM public.perfil_empresa
            WHERE estado_descubrimiento='verificado'""",
        "sin_sitio_con_sri_y_cifras": f"""SELECT count(*) FROM public.v_ficha_empresa f
            WHERE NOT EXISTS (SELECT 1 FROM public.perfil_empresa p
                              WHERE p.expediente=f.expediente
                              AND p.estado_descubrimiento='verificado')
              AND EXISTS (SELECT 1 FROM public.registro_empresa_fuente r
                          WHERE r.expediente=f.expediente AND r.fuente='sri')
              AND EXISTS (SELECT 1 FROM public.v_gold_medida_conciliada m
                          WHERE m.release_key={release} AND m.expediente=f.expediente
                          AND m.status='reported')""",
        "inec_reem_estadisticas_agregadas": "SELECT count(*) FROM public.gold_reem_estadistica",
        "bce_pib_anios": "SELECT count(*) FROM public.v_bce_pib_anual",
    }
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            counts = {k: connection.execute(text(q)).scalar() for k, q in queries.items()}
            cohort = {
                r[0] for r in connection.execute(text("SELECT ruc FROM public.v_ficha_empresa"))
            }
    finally:
        engine.dispose()

    def ruc_overlap(rucs: set[str]) -> dict:
        return {"ruc_en_la_fuente": len(rucs), "en_la_cohorte": len(rucs & cohort)}

    crudo = config.DATOS / "crudo"
    files: dict[str, dict] = {}
    direx = sorted((crudo / "proecuador").glob("direx_*.json"))
    if direx:
        found = set(re.findall(r"(?<!\d)\d{13}(?!\d)", direx[-1].read_text(encoding="utf-8")))
        files["proecuador_direx"] = ruc_overlap(found)
    seps = crudo / "reguladores" / "organizaciones2026"
    if seps.is_file():
        with ZipFile(seps) as archive:
            body = archive.read(archive.namelist()[0]).decode("utf-8", errors="replace")
        files["seps_organizaciones"] = ruc_overlap(set(re.findall(r"(?<!\d)\d{13}(?!\d)", body)))
    banks = crudo / "reguladores" / "bancos.html"
    if banks.is_file():
        found = set(re.findall(r"(?<!\d)\d{13}(?!\d)", banks.read_text(errors="replace")))
        files["superintendencia_de_bancos"] = ruc_overlap(found)
    result = {
        "status": "fuentes_auditadas",
        "empresas_por_fuente": counts,
        "vinculo_por_ruc_en_archivos": files,
        "granularidad": {
            "empresa": ["SCVS", "SRI", "SERCOP", "ProEcuador", "sitio web"],
            "agregada": ["INEC REEM y ENESEM", "BCE", "ARCOTEL", "SEPS", "Superbancos"],
        },
        "nota": "Las fuentes agregadas no se asignan a empresas individuales.",
    }
    text_out = json.dumps(result, ensure_ascii=False, indent=2)
    if destino:
        destino.write_text(text_out + "\n", encoding="utf-8")
    typer.echo(text_out)


def register(app: typer.Typer) -> None:
    app.command("seleccionar-perfiles")(historico_seleccionar_piloto_perfiles)
    app.command("seleccionar-piloto-perfiles")(historico_seleccionar_piloto_perfiles)
    app.command("descubrir-dominios-perfiles")(historico_descubrir_dominios_perfiles)
    app.command("descubrir-sitios-sercop")(historico_descubrir_sitios_sercop)
    app.command("descubrir-sitios-exportadores")(historico_descubrir_sitios_exportadores)
    app.command("comparar-corridas-perfiles")(historico_comparar_corridas_perfiles)
    app.command("comparar-descubrimiento")(historico_comparar_descubrimiento)
    app.command("auditar-fuentes-empresa")(historico_auditar_fuentes_empresa)
    app.command("verificar-idempotencia-perfiles")(historico_verificar_idempotencia_perfiles)
    app.command("capturar-perfiles")(historico_capturar_perfiles)
    app.command("extraer-perfiles")(historico_extraer_perfiles)
    app.command("cargar-perfiles")(historico_cargar_perfiles)
    app.command("evaluar-perfiles")(historico_evaluar_perfiles)
