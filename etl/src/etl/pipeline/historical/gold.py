"""Local Gold releases: bounded computation, integrity gates and atomic publication."""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from contextlib import contextmanager
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq

from etl import common, config
from etl.common import guardar_json, log, sha256_archivo
from etl.contracts import financial_history as history
from etl.pipeline.historical import consolidation, financial_statements, gold_context
from etl.pipeline.historical.audit import resolve_path
from etl.pipeline.historical.gold_aggregates import common_members, materialize_aggregates
from etl.pipeline.historical.gold_indicators import materialize_indicators
from etl.pipeline.historical.gold_io import RowsWriter, atomic_json, identity
from etl.pipeline.historical.gold_measures import (
    MEASURE,
    OBSERVATION,
    OFFICIAL,
    edition_date,
    reconcile_partition,
    source_adapter,
)
from etl.pipeline.historical.shared import write_parquet

RULE_VERSION = "master-v3-approved/local-gold-v1"


def _json(path: Path) -> dict:
    return json.loads(path.read_text())


def active_editions(sources: list[dict]) -> set[str]:
    """Pin edition at dataset level, including keys absent from the latest panel."""
    members = []
    for item in sources:
        sid = item["source_id"]
        metadata = pq.read_metadata(resolve_path(item["output"]))
        provenance = json.loads(metadata.metadata[b"observatorio.provenance"])
        fiscal = re.search(r"(?:estados_financieros/|rankings/)(\d{4})", sid)
        family = (
            "balance"
            if "estados_financieros" in sid
            else "bi_original"
            if "bi_ranking" in sid and sid.startswith("bronze/")
            else "bi"
            if "bi_ranking" in sid
            else "ranking"
        )
        group = (family, fiscal.group(1) if fiscal else "panel")
        members.append((sid, group, edition_date(provenance.get("edition")) or ""))
    latest = {group: max(d for _, g, d in members if g == group) for _, group, _ in members}
    return {sid for sid, group, edition in members if edition == latest[group]}


def plan_gold(
    recovery: Path,
    cohort: Path,
    audit: Path,
    proposal: Path,
    destination: Path,
    include_context: bool = True,
) -> dict:
    recovery, destination = recovery.resolve(), destination.resolve()
    protected = [
        recovery,
        cohort.resolve().parent,
        audit.resolve(),
        proposal.resolve().parent,
        config.CRUDO.resolve(),
        config.PLATA.resolve(),
    ]
    if any(destination.is_relative_to(p) or p.is_relative_to(destination) for p in protected):
        raise ValueError("Gold requiere un destino independiente de todas sus entradas")
    manifest, validation, contract = (
        _json(recovery / "resumen.json"),
        _json(audit / "resumen.json"),
        _json(proposal),
    )
    digest = sha256_archivo(recovery / "resumen.json")
    if manifest["status"] != "extracted_sources_with_coverage_not_gold" or validation["errors"]:
        raise ValueError("Recuperación incompleta o auditoría fallida")
    if (
        validation["provenance"]["manifest_sha256"] != digest
        or contract["manifest_sha256"] != digest
    ):
        raise ValueError("Contrato/auditoría pertenecen a otra recuperación")
    if contract["rule_version"] != consolidation.VERSION:
        raise ValueError("Versión de reglas distinta de la propuesta aprobada")
    if contract.get("indicators") != consolidation.INDICATORS or set(
        contract.get("reported_ratios", [])
    ) != set(consolidation.RATIO_FORMULAS):
        raise ValueError("Indicadores/ratios no coinciden con el contrato aprobado")
    definitions = contract.get("measure_definitions", [])
    if len(definitions) != len(consolidation.BALANCE_MEASURES) + len(consolidation.BI_MONEY) + 2:
        raise ValueError("Definiciones de medidas incompletas o no implementadas")
    for field in definitions:
        name = field.get("source_field")
        if field.get("source") == "bi_original_latest" and name in consolidation.BI_MONEY:
            target, scope = consolidation.BI_TARGETS.get(name, (name, "bi_reported_" + name))
            if (field.get("canonical_target"), field.get("scope"), field.get("unit")) != (
                target,
                scope,
                "USD_nominal",
            ):
                raise ValueError("Ámbito/unidad BI diferente del aprobado")
    if sha256_archivo(cohort) != manifest["cohort_sha256"]:
        raise ValueError("La cohorte no coincide con la recuperación")
    inputs: dict[str, str | None] = {}
    for path in (
        recovery / "resumen.json",
        cohort,
        audit / "resumen.json",
        audit / "empresa_anio.parquet",
        proposal,
        recovery / "cobertura/cuentas.parquet",
        recovery / "cobertura/homologacion.parquet",
    ):
        inputs[str(path.resolve())] = sha256_archivo(path)
    for item in manifest["sources"]:
        for field, digest_field in (("source", "source_sha256"), ("output", "output_sha256")):
            inputs[str(resolve_path(item[field]).resolve())] = item[digest_field]
    for group in ("catalog_references", "scvs_context_references"):
        inputs.update(manifest.get(group, {}))
    if include_context:
        for path in gold_context.context_inputs():
            inputs[str(path.resolve())] = None
    for path in [
        *Path(__file__).parent.glob("gold*.py"),
        Path(consolidation.__file__),
        Path(financial_statements.__file__),
        Path(__file__).with_name("shared.py"),
        Path(financial_statements.financials.__file__),
        Path(history.__file__),
        Path(common.__file__),
    ]:
        inputs[str(path.resolve())] = sha256_archivo(path)
    missing = [p for p in inputs if not Path(p).is_file()]
    if missing:
        raise FileNotFoundError(f"Entradas pendientes: {missing}")
    size = sum(Path(p).stat().st_size for p in inputs)
    panel = validation["panel"]
    observations = sum(i["rows"] for i in manifest["sources"])
    # Reserve both staging and a possible previous release; this is an estimate.
    required = max(
        3 * size, panel["unique_company_year_all_editions"] * 50000 + observations * 1500
    )
    parent = destination
    while not parent.exists():
        parent = parent.parent
    return {
        "status": "plan_only",
        "rule_version": RULE_VERSION,
        "recovery": str(recovery),
        "cohort": str(cohort.resolve()),
        "audit": str(audit.resolve()),
        "proposal": str(proposal.resolve()),
        "destination": str(destination),
        "include_context": include_context,
        "expected_companies": manifest["cohort_rows"],
        "expected_company_years": panel["unique_company_year_all_editions"],
        "expected_observations": observations,
        "source_files": len(manifest["sources"]),
        "input_bytes": size,
        "required_free_bytes": required,
        "free_bytes": shutil.disk_usage(parent).free,
        "inputs": inputs,
        "estimate_basis": "max(3*input bytes, panel*50000 + source rows*1500); estimate",
    }


@contextmanager
def writer_lock(destination: Path):
    path = destination / ".writer.lock"
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.write(descriptor, json.dumps({"pid": os.getpid()}).encode())
        os.close(descriptor)
        yield
    finally:
        path.unlink(missing_ok=True)


def _verify_inputs(plan: dict) -> tuple[dict, dict]:
    digests, signatures = {}, {}
    for filename, expected in plan["inputs"].items():
        path = Path(filename)
        before = path.stat()
        actual = sha256_archivo(path)
        after = path.stat()
        if expected is not None and actual != expected:
            raise ValueError(f"Hash de entrada distinto: {path}")
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError(f"Entrada cambió durante verificación: {path}")
        digests[filename] = actual
        signatures[filename] = (after.st_size, after.st_mtime_ns)
    return digests, signatures


def verify_release(release: Path) -> dict:
    manifest = _json(release / "manifest.json")
    if manifest["status"] != "validated_local_gold":
        raise ValueError("Release Gold incompleto")
    for item in manifest["outputs"]:
        path = release / item["path"]
        if (
            sha256_archivo(path) != item["sha256"]
            or pq.read_metadata(path).num_rows != item["rows"]
        ):
            raise ValueError(f"Integridad de Gold fallida: {path}")
    return manifest


def _publish(destination: Path, release: Path, manifest: dict) -> dict:
    pointer = {
        "release": str(release.relative_to(destination)),
        "fingerprint": manifest["fingerprint"],
        "manifest_sha256": sha256_archivo(release / "manifest.json"),
        "status": manifest["status"],
    }
    atomic_json(destination / "current.json", pointer)
    return pointer


def seal_stage(stage: Path) -> None:
    """Persist files and directory entries before making the pointer durable."""
    for path in stage.rglob("*"):
        if path.is_file():
            with path.open("rb") as stream:
                os.fsync(stream.fileno())
    for path in [*sorted((p for p in stage.rglob("*") if p.is_dir()), reverse=True), stage]:
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def release_report(pointer: dict, manifest: dict, reused: bool) -> dict:
    return {
        **pointer,
        "reused": reused,
        "cohort_rows": manifest["cohort_rows"],
        "observed_company_years": manifest["observed_company_years"],
        "observations_preserved": manifest["observations_preserved"],
        "quality": manifest["quality"],
        "context": manifest["context"],
    }


def verify_current(destination: Path) -> dict:
    pointer = _json(destination / "current.json")
    release = destination / pointer["release"]
    if not release.resolve().is_relative_to((destination / "releases").resolve()):
        raise ValueError("Puntero fuera del almacén de releases")
    if sha256_archivo(release / "manifest.json") != pointer["manifest_sha256"]:
        raise ValueError("Hash del manifiesto distinto del puntero")
    return verify_release(release)


def materialize_gold(plan: dict) -> dict:
    destination = Path(plan["destination"])
    destination.mkdir(parents=True, exist_ok=True)
    with writer_lock(destination):
        digests, signatures = _verify_inputs(plan)
        fingerprint = identity(RULE_VERSION, digests, plan["include_context"])
        release = destination / "releases" / fingerprint
        if release.exists():
            manifest = verify_release(release)
            return release_report(_publish(destination, release, manifest), manifest, True)
        if shutil.disk_usage(destination).free < plan["required_free_bytes"]:
            raise ValueError("Espacio libre insuficiente para Gold y staging; consulte --plan")
        stage = destination / ".staging" / (fingerprint + "-" + uuid.uuid4().hex)
        stage.mkdir(parents=True)
        guardar_json(stage / "manifest.json", {"status": "building", "fingerprint": fingerprint})
        try:
            manifest = _build(plan, stage, digests, fingerprint)
            for filename, expected in signatures.items():
                stat = Path(filename).stat()
                if (stat.st_size, stat.st_mtime_ns) != expected:
                    raise ValueError(f"Entrada cambió durante materialización: {filename}")
            guardar_json(stage / "manifest.json", manifest)
            log.info("Gold: verificando hashes de salida antes de publicar")
            verify_release(stage)
            seal_stage(stage)
            release.parent.mkdir(parents=True, exist_ok=True)
            stage.rename(release)
            descriptor = os.open(release.parent, os.O_RDONLY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            return release_report(_publish(destination, release, manifest), manifest, False)
        except Exception as error:
            if stage.exists():
                guardar_json(
                    stage / "failure.json", {"status": "failed_not_published", "error": str(error)}
                )
            raise


def _build(plan: dict, stage: Path, digests: dict, fingerprint: str) -> dict:
    recovery = Path(plan["recovery"])
    source_manifest = _json(recovery / "resumen.json")
    active = active_editions(source_manifest["sources"])
    cohort = pl.read_parquet(plan["cohort"])
    observed = pl.read_parquet(Path(plan["audit"]) / "empresa_anio.parquet")
    if (
        cohort.height != plan["expected_companies"]
        or cohort["expediente"].n_unique() != cohort.height
    ):
        raise ValueError("Membresía de cohorte inválida")
    if (
        observed.height != plan["expected_company_years"]
        or observed.unique().height != observed.height
    ):
        raise ValueError("Panel observado inválido")
    if observed.join(cohort.select("expediente"), on="expediente", how="anti").height:
        raise ValueError("Panel contiene empresas fuera de cohorte")
    provenance = {
        "fingerprint": fingerprint,
        "rule_version": RULE_VERSION,
        "recovery_manifest_sha256": digests[str((recovery / "resumen.json").resolve())],
        "approval": "user_approved_master_plan_v3",
        "monetary_basis": "nominal_only",
    }
    write_parquet(cohort, stage / "empresa.parquet", provenance)
    write_parquet(observed, stage / "empresa_anio.parquet", provenance)
    grid = (
        cohort.select("expediente", "categoria_referencia")
        .join(pl.DataFrame({"anio": list(range(2012, 2026))}), how="cross")
        .join(
            observed.with_columns(pl.lit(True).alias("observed")),
            on=["expediente", "anio"],
            how="left",
        )
        .with_columns(pl.col("observed").fill_null(False))
    )
    write_parquet(
        grid.sort("expediente", "anio"), stage / "cobertura_empresa_anio.parquet", provenance
    )
    years = sorted(observed["anio"].unique().to_list())
    observation_rows, previous, previous_year = 0, {}, None
    for year in years:
        log.info("Gold %s: candidatas, conciliación e indicadores", year)
        if shutil.disk_usage(stage).free < 128 * 1024 * 1024:
            raise ValueError("Reserva mínima de disco agotada; no publicar salida parcial")
        with (
            RowsWriter(
                stage / f"observacion_fuente/{year}.parquet", OBSERVATION, provenance
            ) as obs,
            RowsWriter(stage / f"medida_observada/{year}.parquet", MEASURE, provenance) as measures,
            RowsWriter(stage / f"ratio_oficial/{year}.parquet", OFFICIAL, provenance) as official,
        ):
            for item in source_manifest["sources"]:
                for observation, candidates, ratios in source_adapter(
                    item, year, item["source_id"] in active
                ):
                    obs.append(observation)
                    for row in candidates:
                        measures.append(row)
                    for row in ratios:
                        official.append(row)
        observation_rows += obs.rows
        actual_keys = pl.read_parquet(
            stage / f"observacion_fuente/{year}.parquet", columns=["expediente", "anio"]
        ).unique()
        expected_keys = observed.filter(pl.col("anio") == year)
        if (
            actual_keys.join(expected_keys, on=["expediente", "anio"], how="anti").height
            or expected_keys.join(actual_keys, on=["expediente", "anio"], how="anti").height
        ):
            raise ValueError("Panel Gold distinto de las claves observadas auditadas")
        reconcile_partition(
            stage / f"medida_observada/{year}.parquet",
            stage / f"medida_conciliada/{year}.parquet",
            provenance,
        )
        previous = materialize_indicators(
            stage / f"medida_conciliada/{year}.parquet",
            stage / f"indicador/{year}.parquet",
            observed.filter(pl.col("anio") == year),
            previous,
            previous_year,
            year,
            provenance,
        )
        previous_year = year
    with RowsWriter(
        stage / "observacion_fuente/snapshots.parquet", OBSERVATION, provenance
    ) as snapshots:
        for item in source_manifest["sources"]:
            for observation, _, _ in source_adapter(item, None, item["source_id"] in active):
                snapshots.append(observation)
    observation_rows += snapshots.rows
    if observation_rows != plan["expected_observations"]:
        raise ValueError("No se conservaron todas las observaciones de las fuentes recuperadas")
    attributes = pl.concat(
        [
            pl.scan_parquet(stage / f"observacion_fuente/{year}.parquet")
            .group_by("expediente", "anio")
            .agg(
                pl.len().alias("source_observations"),
                pl.col("ciiu_original")
                .drop_nulls()
                .str.strip_chars()
                .str.to_uppercase()
                .unique()
                .sort()
                .alias("ciiu_observados"),
                pl.col("categoria_historica")
                .drop_nulls()
                .unique()
                .sort()
                .alias("categorias_historicas"),
            )
            for year in years
        ]
    ).collect(engine="streaming")
    panel = (
        observed.join(
            cohort.select("expediente", "categoria_referencia"), on="expediente", validate="m:1"
        )
        .join(attributes, on=["expediente", "anio"], validate="1:1")
        .with_columns((pl.col("ciiu_observados").list.len() > 1).alias("ciiu_source_conflict"))
    )
    write_parquet(panel.sort("expediente", "anio"), stage / "empresa_anio.parquet", provenance)
    common, variable = common_members(stage, years, observed)
    write_parquet(
        pl.DataFrame({"expediente": sorted(common)}, schema={"expediente": pl.Int64}),
        stage / "panel_comun_observado.parquet",
        provenance,
    )
    write_parquet(variable, stage / "panel_comun_variables.parquet", provenance)
    materialize_aggregates(stage, years, cohort, observed, common, variable, provenance)
    # Persistent references, never another copy of the wide account datasets.
    refs = [
        {
            "source_id": item["source_id"],
            "path": str(resolve_path(item["output"]).resolve()),
            "sha256": item["output_sha256"],
            "rows": item["rows"],
            "active_edition": item["source_id"] in active,
        }
        for item in source_manifest["sources"]
    ]
    write_parquet(pl.DataFrame(refs), stage / "referencias_fuentes.parquet", provenance)
    for filename in ("cuentas.parquet", "homologacion.parquet", "diccionario.parquet"):
        path = recovery / "cobertura" / filename
        write_parquet(pl.read_parquet(path), stage / "catalogos" / filename, provenance)
    context = (
        gold_context.materialize_context(stage, provenance)
        if plan["include_context"]
        else {"enabled": False, "scope": "SCVS_only"}
    )
    quality = validate_stage(stage, years, observed)
    outputs = [
        {
            "path": str(path.relative_to(stage)),
            "sha256": sha256_archivo(path),
            "rows": pq.read_metadata(path).num_rows,
        }
        for path in sorted(stage.rglob("*.parquet"))
    ]
    return {
        "status": "validated_local_gold",
        "fingerprint": fingerprint,
        "rule_version": RULE_VERSION,
        "cohort_rows": cohort.height,
        "observed_company_years": observed.height,
        "observations_preserved": observation_rows,
        "common_panel_companies": len(common),
        "inputs": digests,
        "outputs": outputs,
        "context": context,
        "quality": quality,
        "real_company_amounts_generated": False,
        "publication": "local_atomic_current_pointer",
    }


def validate_stage(stage: Path, years: list[int], observed: pl.DataFrame) -> dict:
    """Relational gates run before anything becomes the current release."""
    report = {
        "selected_employment_from_original": 0,
        "original_employment_invalid": 0,
        "indicator_status": {},
        "reconciliation_status": {},
    }
    for year in years:
        measures = pl.scan_parquet(stage / f"medida_observada/{year}.parquet")
        reconciled = pl.read_parquet(stage / f"medida_conciliada/{year}.parquet")
        if (
            reconciled.select("expediente", "anio", "concept", "scope", "unit").unique().height
            != reconciled.height
        ):
            raise ValueError("Grano duplicado en medidas conciliadas")
        bad = reconciled.filter(
            pl.col("ratio_eligible")
            & (
                pl.col("value_exact").is_null()
                | (pl.col("quality_flags").list.len() > 0)
                | ~pl.col("status").is_in(["reported", "derived"])
            )
        )
        if bad.height:
            raise ValueError("Medidas no elegibles habilitadas para ratios")
        selected = reconciled.filter(pl.col("selected_measure_id").is_not_null()).select(
            pl.col("selected_measure_id").alias("measure_id"), "concept"
        )
        candidates = measures.select(
            "measure_id", "family", "active_edition", "quarantined", "status"
        ).collect()
        joined = selected.join(candidates, on="measure_id", how="left", validate="1:1")
        if joined.filter(
            pl.col("family").is_null()
            | ~pl.col("active_edition")
            | pl.col("quarantined")
            | ~pl.col("status").is_in(["reported", "derived"])
        ).height:
            raise ValueError("Selección sin candidata elegible o de edición archivada")
        report["selected_employment_from_original"] += joined.filter(
            (pl.col("concept") == "empleados") & (pl.col("family") == "bi_original")
        ).height
        report["original_employment_invalid"] += (
            measures.filter(
                (pl.col("concept") == "empleados")
                & (pl.col("family") == "bi_original")
                & pl.col("active_edition")
                & (pl.col("status") == "invalid")
            )
            .select(pl.len())
            .collect()
            .item()
        )
        for row in reconciled.group_by("status").len().to_dicts():
            report["reconciliation_status"][row["status"]] = (
                report["reconciliation_status"].get(row["status"], 0) + row["len"]
            )
        indicators = pl.read_parquet(stage / f"indicador/{year}.parquet")
        if indicators.height != observed.filter(pl.col("anio") == year).height * (
            len(consolidation.INDICATORS) - 1
        ):
            raise ValueError("Cobertura incompleta de indicadores calculados/no calculables")
        if indicators.select("expediente", "indicator").unique().height != indicators.height:
            raise ValueError("Indicador empresarial duplicado")
        if indicators.filter(
            (pl.col("status") == "calculated")
            & (pl.col("value").is_null() | (pl.col("operand_ids").list.len() == 0))
        ).height:
            raise ValueError("Indicador calculado sin valor o sin procedencia")
        for row in indicators.group_by("status").len().to_dicts():
            report["indicator_status"][row["status"]] = (
                report["indicator_status"].get(row["status"], 0) + row["len"]
            )
        hhi = pl.read_parquet(stage / f"indicador_categoria/{year}.parquet")
        if hhi.filter(
            pl.col("value").is_not_null() & ((pl.col("value") <= 0) | (pl.col("value") > 1))
        ).height:
            raise ValueError("HHI fuera de (0,1]")
        aggregate = pl.read_parquet(stage / f"agregado_cohorte/{year}.parquet")
        if aggregate.filter(
            ((pl.col("reported_values") == 0) & pl.col("sum_reported_exact").is_not_null())
            | ((pl.col("eligible_values") == 0) & pl.col("sum_eligible_exact").is_not_null())
        ).height:
            raise ValueError("Cero artificial en agregados sin observaciones")
    return report


def lazy_accounts(destination: Path, source_id: str, variables: list[str]) -> pl.LazyFrame:
    """Access every additional account from an immutable referenced recovery file."""
    pointer = _json(destination / "current.json")
    release = destination / pointer["release"]
    if sha256_archivo(release / "manifest.json") != pointer["manifest_sha256"]:
        raise ValueError("Puntero Gold inconsistente")
    manifest = _json(release / "manifest.json")
    reference_digest = next(
        o["sha256"] for o in manifest["outputs"] if o["path"] == "referencias_fuentes.parquet"
    )
    if sha256_archivo(release / "referencias_fuentes.parquet") != reference_digest:
        raise ValueError("Índice de referencias alterado")
    references = pl.read_parquet(release / "referencias_fuentes.parquet").filter(
        pl.col("source_id") == source_id
    )
    if references.height != 1:
        raise ValueError("Fuente desconocida o ambigua")
    ref = references.row(0, named=True)
    if sha256_archivo(Path(ref["path"])) != ref["sha256"]:
        raise ValueError("La referencia persistente fue alterada")
    scan = pl.scan_parquet(ref["path"])
    keys = [
        c for c in ("expediente", "anio", "ramo", "source_record") if c in scan.collect_schema()
    ]
    return scan.select(*keys, *[v for v in variables if v not in keys])
