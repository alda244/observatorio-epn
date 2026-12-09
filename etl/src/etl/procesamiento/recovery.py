"""Lossless cohort extraction and compact, explicit historical coverage matrices."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import polars as pl
import pyarrow as pa
import pyarrow.csv as arrow_csv
import pyarrow.parquet as pq

from etl import config
from etl.common import guardar_json, log, sha256_archivo
from etl.contracts.financial_history import BI_MONEY, RATIO_FORMULAS
from etl.pipeline.historical import financial_statements as fs
from etl.pipeline.historical.shared import PLATA_HISTORICO, write_parquet

STATUS = {
    0: "faltante",
    1: "reportado_cero",
    2: "reportado",
    3: "derivado_cero",
    4: "derivado",
    5: "ambiguo",
    6: "token_invalido",
    7: "sin_cuenta_en_catalogo",
}
DIMENSIONS = [
    "expediente",
    "anio",
    "categoria_referencia",
    "categoria_historica",
    "ramo",
    "source_row",
    "source_record",
    "source_id",
    "source_edition",
    "identity_link",
    "ruc_conflict",
]
QUALITY = [
    "balance_descuadrado",
    "cifra_invalida",
    "activo_negativo",
    "pasivo_negativo",
    "expediente_duplicado",
    "rejection_reason",
    "motivo_descarte",
]


def historical_sources() -> list[Path]:
    sources = []
    for year in range(2012, 2026):
        for folder, name in (("estados_financieros", "financieros"), ("rankings", "ranking")):
            parent = PLATA_HISTORICO / f"scvs/{folder}/{year}"
            sources.append(parent / f"{name}.parquet")
            sources.extend(sorted(parent.glob(f"{name}_rechazados.parquet")))
        edition, _ = fs._canonical_edition(year)
        for candidate in fs._editions(year).values():
            if candidate.date != edition.date:
                sources.extend(candidate.balances)
    sources.extend(
        PLATA_HISTORICO / f"scvs/atributos/{name}.parquet" for name in ("bi_ranking", "bi_compania")
    )
    # Silver BI does not retain original string tokens: extract them from every edition.
    sources.extend(sorted((config.CRUDO / "scvs/atributos/2025").glob("bi_ranking_*.csv")))
    sources.extend(sorted((config.CRUDO / "scvs/atributos/2025").glob("bi_compania_*.csv")))
    return sources


def source_context(source: Path) -> dict:
    if source.suffix == ".parquet":
        provenance = json.loads(
            pq.read_metadata(source).metadata.get(b"observatorio.provenance", b"{}")
        )
        relative = source.relative_to(PLATA_HISTORICO)
        result = {
            "id": relative.as_posix(),
            "output": relative.as_posix(),
            "edition": str(
                provenance.get("edicion") or provenance.get("fecha_corte") or "sin_fecha"
            ),
            "parent_provenance": provenance,
            "quality_evaluated": True,
        }
        summary = source.parent / "resumen.json"
        if source.stem in ("bi_ranking", "bi_compania") and summary.exists():
            result["edition"] = json.loads(summary.read_text())[source.stem]["edicion_vigente"]
        quality = source.with_name("calidad.json")
        if quality.exists():
            result["quality"] = json.loads(quality.read_text())
        if source.name == "financieros.parquet":
            edition, _ = fs._canonical_edition(int(source.parent.name))
            result["catalogs"] = [str(p) for p in edition.catalogs]
        return result
    relative = source.relative_to(config.CRUDO)
    edition = (
        source.stem.rsplit("_", 1)[-1]
        if source.suffix == ".csv"
        else fs.EDITION_SUFFIX.match(source.name).group(4)
    )
    result = {
        "id": "bronze/" + relative.as_posix(),
        "output": "ediciones/" + relative.with_suffix(".parquet").as_posix(),
        "edition": edition or "sin_fecha",
        "quality_evaluated": False,
        "parent_provenance": {"bronze": str(source)},
    }
    if source.suffix == ".txt":
        catalog = source.with_name(source.name.replace("balances_", "catalogo_", 1))
        if not catalog.exists():
            raise FileNotFoundError(catalog)
        result["catalogs"] = [str(catalog)]
    return result


def plan_recovery(cohort: Path, destination: Path) -> dict:
    sources = historical_sources()
    missing = [str(p) for p in sources if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Fuentes pendientes: {missing}")
    parent = destination.resolve()
    while not parent.exists():
        parent = parent.parent
    size = sum(p.stat().st_size for p in sources)
    return {
        "cohort_rows": pq.read_metadata(cohort).num_rows,
        "inputs": [{"source": str(p), "bytes": p.stat().st_size} for p in sources],
        "input_bytes": size,
        "free_bytes": shutil.disk_usage(parent).free,
        "required_free_bytes": 2 * size,
        "destination": str(destination),
        "status": "plan_only_no_extraction",
    }


def read_selected(source: Path, keys: pl.DataFrame) -> pl.DataFrame:
    if source.suffix == ".txt":
        # Arrow decodes Latin-1 in bounded batches; only selected rows are retained.
        with source.open(encoding="latin-1", newline="") as stream:
            header = next(csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE))
        rename = dict(zip(header[:7], fs.financials.IDENTIFICACION, strict=True))
        reader = arrow_csv.open_csv(
            source,
            read_options=arrow_csv.ReadOptions(encoding="latin1", block_size=1 << 22),
            parse_options=arrow_csv.ParseOptions(delimiter="\t", quote_char=False),
            convert_options=arrow_csv.ConvertOptions(column_types={c: pa.string() for c in header}),
        )
        parts, offset = [], 2
        for batch in reader:
            frame = (
                pl.from_arrow(batch).rename(rename).with_row_index("source_record", offset=offset)
            )
            offset += frame.height
            frame = frame.with_columns(
                pl.col("anio").alias("raw_anio"),
                pl.col("expediente").alias("raw_expediente"),
                pl.lit(fs._ramo_number(source)).alias("ramo"),
            )
            frame = frame.with_columns(
                pl.col("anio").cast(pl.Int64, strict=False),
                pl.col("expediente").cast(pl.Int64, strict=False),
            )
            parts.append(
                frame.filter(pl.col("anio").is_between(2012, 2025)).join(
                    keys.select("expediente"), on="expediente", how="semi"
                )
            )
        if not parts:
            raise ValueError(f"Archivo Bronze vacío: {source}")
        return pl.concat(parts)
    if source.suffix == ".parquet":
        scan = pl.scan_parquet(source).with_row_index("source_record")
    else:
        scan = pl.scan_csv(
            source, infer_schema=False, row_index_name="source_record", row_index_offset=2
        )
        for key in ("expediente", "anio"):
            if key in scan.collect_schema():
                scan = scan.with_columns(
                    pl.col(key).alias("raw_" + key), pl.col(key).cast(pl.Int64, strict=False)
                )
    if "anio" in scan.collect_schema():
        scan = scan.filter(pl.col("anio").is_between(2012, 2025))
    return scan.join(keys.select("expediente").lazy(), on="expediente", how="semi").collect(
        engine="streaming"
    )


def coverage_matrix(frame: pl.DataFrame, context: dict) -> tuple[pl.DataFrame, list[dict]]:
    """Wide UInt8 cells encode variable status, retaining source observation grain."""
    variables = [
        c
        for c in frame.columns
        if c not in DIMENSIONS + QUALITY
        and not c.startswith("raw_")
        and not (c.endswith("_derivado") and frame.schema[c] == pl.Boolean)
    ]
    is_financial = context["id"].endswith("/financieros.parquet")
    mappings = context.get("quality", {}).get("calidad", {}).get("homologacion", {})
    catalogs = {
        fs._ramo_number(Path(p)): fs.read_catalog(Path(p)) for p in context.get("catalogs", [])
    }
    if is_financial:
        variables = sorted(set(variables) | set(fs.CONCEPT_LABELS))
    expressions, dictionary = [], []
    for name in variables:
        dtype = frame.schema.get(name)
        if dtype is None:
            state = pl.lit(7)
        else:
            value = pl.col(name)
            missing = value.is_null()
            numeric = dtype.is_numeric() and dtype != pl.Boolean
            invalid = pl.lit(False)
            zero = value == 0 if numeric else pl.lit(False)
            if dtype == pl.String:
                missing = missing | (value.str.strip_chars() == "")
                if (
                    name in BI_MONEY
                    or name in RATIO_FORMULAS
                    or name in ("n_empleados", "posicion_general")
                    or name.startswith("CUENTA_")
                ):
                    token = value.str.strip_chars()
                    # Coverage must not turn sub-micro amounts into zeros by casting.
                    numeric_token = token.str.contains(
                        r"^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?$"
                    )
                    zero = token.str.contains(r"^[+-]?(?:0+(?:[.,]0*)?|[.,]0+)(?:[eE][+-]?\d+)?$")
                    invalid = ~missing & ~numeric_token
            if dtype.is_float():
                invalid = value.is_not_null() & ~value.is_finite()
            raw_name = "raw_" + name
            if raw_name in frame.columns and frame.schema[raw_name] == pl.String:
                invalid = invalid | (
                    value.is_null()
                    & pl.col(raw_name).is_not_null()
                    & (pl.col(raw_name).str.strip_chars() != "")
                )
            state = pl.when(invalid).then(6).when(missing).then(0).when(zero).then(1).otherwise(2)
            if name + "_derivado" in frame.columns:
                state = (
                    pl.when(pl.col(name + "_derivado"))
                    .then(pl.when(zero).then(3).otherwise(4))
                    .otherwise(state)
                )
        if is_financial:
            for ramo, concepts in mappings.get("conceptos_sin_codigo_por_ramo", {}).items():
                if name in concepts:
                    state = pl.when(pl.col("ramo") == ramo).then(7).otherwise(state)
            for ramo, concepts in mappings.get(
                "conceptos_ambiguos_sin_jerarquia_por_ramo", {}
            ).items():
                if name in concepts:
                    state = pl.when(pl.col("ramo") == ramo).then(5).otherwise(state)
            if name + "_derivado" in frame.columns:
                state = (
                    pl.when(pl.col(name + "_derivado"))
                    .then(pl.when(pl.col(name) == 0).then(3).otherwise(4))
                    .otherwise(state)
                )
        if name.startswith(("cuenta_", "CUENTA_")):
            code = name.split("_", 1)[1]
            for ramo, catalog in catalogs.items():
                if code not in catalog:
                    state = (
                        pl.when((pl.col("ramo") == ramo) & pl.col(name).is_null())
                        .then(7)
                        .otherwise(state)
                    )
        expressions.append(state.cast(pl.UInt8).alias(name))
        dictionary.append(
            {
                "source_id": context["id"],
                "source_edition": context["edition"],
                "variable": name,
                "dtype": str(dtype) if dtype else "not_in_schema",
                "raw_variable": "raw_" + name if "raw_" + name in frame.columns else None,
            }
        )
    dims = [c for c in DIMENSIONS + QUALITY if c in frame.columns]
    return frame.select(*dims, *expressions), dictionary


def observation_grid(frame: pl.DataFrame, keys: pl.DataFrame, context: dict) -> pl.DataFrame:
    """Explicit absence by company/year/source; snapshots never gain historical years."""
    temporal = "anio" in frame.columns
    source_id = context["id"]
    if temporal:
        relative = Path(source_id)
        year = relative.parent.name
        if (
            year.isdigit()
            and 2012 <= int(year) <= 2025
            and ("estados_financieros" in relative.parts or "rankings" in relative.parts)
        ):
            years = [int(year)]
        else:
            # Bronze financial paths contain the fiscal year in the file's parent.
            years = (
                list(range(2012, 2026))
                if "balances_" not in relative.name
                else [int(relative.name.split("_")[1])]
            )
        years = sorted(set(years) | set(frame["anio"].drop_nulls().to_list()))
        base = keys.select("expediente", "categoria_referencia").join(
            pl.DataFrame({"anio": years}), how="cross"
        )
        counts = frame.group_by("expediente", "anio").len(name="observaciones")
        base = base.join(counts, on=["expediente", "anio"], how="left")
    else:
        base = (
            keys.select("expediente", "categoria_referencia")
            .join(
                frame.group_by("expediente").len(name="observaciones"), on="expediente", how="left"
            )
            .with_columns(pl.lit(None, dtype=pl.Int64).alias("anio"))
        )
    return base.with_columns(
        pl.col("observaciones").fill_null(0),
        pl.lit(source_id).alias("source_id"),
        pl.lit(context["edition"]).alias("source_edition"),
    )


def extract_history(cohort: Path, destination: Path) -> dict:
    from etl.pipeline.historical.selection import category_expr

    keys = pl.read_parquet(cohort)
    if (
        keys["expediente"].n_unique() != keys.height
        or keys["expediente"].null_count()
        or keys.filter(pl.col("expediente") <= 0).height
    ):
        raise ValueError("Cohorte con claves duplicadas o nulas")
    if (
        keys["categoria_referencia"].null_count()
        or not keys["categoria_referencia"].is_in(["TEC", "G", "C", "M", "K"]).all()
    ):
        raise ValueError("Categoría de referencia inválida")
    if (
        destination.resolve().is_relative_to(PLATA_HISTORICO.resolve())
        or destination.resolve().is_relative_to(config.CRUDO.resolve())
        or cohort.resolve().is_relative_to(destination.resolve())
    ):
        raise ValueError(
            "Use un destino fuera de Bronze, Plata histórico y el directorio de cohorte"
        )
    sources = historical_sources()
    for source in sources:
        if not source.exists():
            raise FileNotFoundError(source)
    parent = destination.resolve()
    while not parent.exists():
        parent = parent.parent
    required = sum(p.stat().st_size for p in sources)
    if shutil.disk_usage(parent).free < 2 * required:
        raise ValueError("Espacio insuficiente: reserve dos veces el tamaño de entrada")
    cohort_hash = sha256_archivo(cohort)
    outputs, grids, variables, references, account_dictionary, bindings = [], [], [], {}, [], []
    # An existing success manifest must never describe a partial replacement.
    destination.mkdir(parents=True, exist_ok=True)
    guardar_json(destination / "resumen.json", {"status": "running", "cohort_sha256": cohort_hash})
    for source in sources:
        context = source_context(source)
        log.info("Recuperando %s", context["id"])
        frame = read_selected(source, keys)
        source_rows = frame.height
        extra = [c for c in ("ruc_referencia",) if c in keys.columns and c not in frame.columns]
        frame = frame.join(
            keys.select("expediente", "categoria_referencia", *extra),
            on="expediente",
            how="left",
            validate="m:1",
        )
        if frame.height != source_rows:
            raise ValueError("La integración multiplicó observaciones")
        if "anio" in frame.columns:
            ciiu = next((c for c in ("ciiu", "ciiu_n6") if c in frame.columns), None)
            if ciiu:
                frame = frame.with_columns(category_expr(ciiu).alias("categoria_historica"))
        ruc_conflict = pl.lit(False)
        if {"ruc", "ruc_referencia"} <= set(frame.columns):
            ruc_conflict = (
                pl.col("ruc").is_not_null()
                & (pl.col("ruc").str.strip_chars() != "")
                & pl.col("ruc_referencia").is_not_null()
                & (pl.col("ruc").str.strip_chars() != pl.col("ruc_referencia"))
            )
        frame = frame.with_columns(
            pl.lit(context["id"]).alias("source_id"),
            pl.lit(context["edition"]).alias("source_edition"),
            pl.lit("expediente_scvs").alias("identity_link"),
            ruc_conflict.alias("ruc_conflict"),
        ).sort("source_record")
        provenance = {
            **context,
            "source": str(source),
            "source_sha256": sha256_archivo(source),
            "cohort_sha256": cohort_hash,
        }
        provenance.pop("quality", None)
        provenance["record_locator"] = (
            "source_record: índice Parquet desde 0"
            if source.suffix == ".parquet"
            else "source_record: registro CSV/TSV desde 2 (cabecera=1)"
        )
        target = destination / context["output"]
        write_parquet(frame, target, provenance)
        matrix, dictionary = coverage_matrix(frame, context)
        matrix_path = destination / "cobertura/variables" / context["output"]
        write_parquet(matrix, matrix_path, {**provenance, "status_codes": STATUS})
        grid = observation_grid(frame, keys, context)
        if grid["observaciones"].sum() != frame.height:
            raise ValueError("La matriz de cobertura perdió observaciones de fuente")
        grids.append(grid)
        variables.extend(dictionary)
        for catalog in context.get("catalogs", []):
            references[catalog] = sha256_archivo(Path(catalog))
            accounts = fs.read_catalog(Path(catalog))
            for code, label in accounts.items():
                account_dictionary.append(
                    {
                        "source_id": context["id"],
                        "source_edition": context["edition"],
                        "ramo": fs._ramo_number(Path(catalog)),
                        "codigo": code,
                        "etiqueta": label,
                        "catalogo": catalog,
                    }
                )
            codes, _, ambiguous = fs.resolve_ramo_codes(accounts)
            for concept, code in codes.items():
                components = fs.DERIVED_FROM_COMPONENTS.get(concept, ())
                can_derive = bool(components and all(codes.get(c) for c in components))
                state = (
                    "reportado"
                    if code
                    else "ambiguo"
                    if concept in ambiguous
                    else "derivable"
                    if can_derive
                    else "sin_codigo"
                )
                bindings.append(
                    {
                        "source_id": context["id"],
                        "source_edition": context["edition"],
                        "ramo": fs._ramo_number(Path(catalog)),
                        "concepto": concept,
                        "codigo": code,
                        "estado_resolucion": state,
                        "candidatos_ambiguos": json.dumps(ambiguous.get(concept, [])),
                        "componentes": json.dumps(components) if can_derive and not code else None,
                    }
                )
        outputs.append(
            {
                "source": str(source),
                "source_id": context["id"],
                "output": str(target),
                "source_sha256": provenance["source_sha256"],
                "output_sha256": sha256_archivo(target),
                "rows": frame.height,
                "ruc_conflicts": int(frame["ruc_conflict"].sum()),
                "coverage": str(matrix_path),
                "variables": len(dictionary),
                "quality_evaluated": context["quality_evaluated"],
            }
        )
    coverage = pl.concat(grids, how="diagonal_relaxed")
    write_parquet(
        coverage,
        destination / "cobertura/empresa_anio_fuente.parquet",
        {"cohort_sha256": cohort_hash, "absence": "observaciones=0; no imputation"},
    )
    write_parquet(
        pl.DataFrame(variables),
        destination / "cobertura/diccionario.parquet",
        {
            "status_codes": STATUS,
            "layout": "wide variables; absent observations in company/year/source grid",
        },
    )
    if account_dictionary:
        write_parquet(
            pl.DataFrame(account_dictionary),
            destination / "cobertura/cuentas.parquet",
            {"join": "source_id/source_edition/ramo/codigo; never code alone"},
        )
        write_parquet(
            pl.DataFrame(bindings),
            destination / "cobertura/homologacion.parquet",
            {"join": "source_id/source_edition/ramo/concepto; derivable is not derived"},
        )
    result = {
        "cohort_rows": keys.height,
        "cohort_sha256": cohort_hash,
        "status": "extracted_sources_with_coverage_not_gold",
        "sources": outputs,
        "catalog_references": references,
        "coverage_rows": coverage.height,
        "missing_observations": coverage.filter(pl.col("observaciones") == 0).height,
        "status_codes": STATUS,
        "scvs_context_references": {
            str(p): sha256_archivo(p)
            for p in sorted((PLATA_HISTORICO / "scvs/atributos").glob("*.parquet"))
            if p.stem in ("bi_ciiu", "bi_segmento", "indicadores_sector")
        },
    }
    guardar_json(destination / "resumen.json", result)
    return result
