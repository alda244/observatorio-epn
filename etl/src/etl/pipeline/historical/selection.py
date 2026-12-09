"""Reference cohort reconciliation and source-preserving historical extraction."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import polars as pl

from etl import config
from etl.common import guardar_json, sha256_archivo
from etl.pipeline.historical.shared import PLATA_HISTORICO, write_parquet

DESTINO = config.DATOS / "seleccion/cohorte"
BASELINE_FILE = Path("universo/2025/universo_2025.csv")


def category_expr(column: str) -> pl.Expr:
    ciiu = pl.col(column).str.strip_chars().str.to_uppercase()
    return (
        pl.when(ciiu.str.contains(r"^(J61|J62|J63|J582)"))
        .then(pl.lit("TEC"))
        .when(ciiu.str.slice(0, 1).is_in(["G", "C", "M", "K"]))
        .then(ciiu.str.slice(0, 1))
        .otherwise(None)
    )


def classify(frame: pl.DataFrame) -> pl.DataFrame:
    """Keep original criteria: all TEC; G/C/M/K with sales strictly over USD 1M."""
    if (
        frame["expediente"].null_count()
        or frame["expediente"].n_unique() != frame.height
        or frame.filter(pl.col("expediente") <= 0).height
    ):
        raise ValueError("La referencia exige expediente único y no nulo")
    frame = frame.with_columns(category_expr("ciiu").alias("categoria_referencia"))
    reason = (
        pl.when(pl.col("categoria_referencia").is_null())
        .then(pl.lit("fuera_categorias"))
        .when(pl.col("categoria_referencia") == "TEC")
        .then(pl.lit("incluida_tec"))
        .when(pl.col("ventas").is_null())
        .then(pl.lit("ventas_faltantes"))
        .when(pl.col("ventas") > 1_000_000)
        .then(pl.lit("incluida_mediana_grande"))
        .otherwise(pl.lit("ventas_hasta_un_millon"))
    )
    return frame.with_columns(reason.alias("motivo_seleccion")).with_columns(
        pl.col("motivo_seleccion").str.starts_with("incluida_").alias("seleccionada")
    )


def reconcile(candidates: pl.DataFrame, baseline: pl.DataFrame) -> pl.DataFrame:
    if baseline["expediente"].null_count() or baseline["expediente"].n_unique() != baseline.height:
        raise ValueError("La cohorte anterior exige expediente único y no nulo")
    old = baseline.select(
        "expediente",
        pl.col("grupo").alias("categoria_anterior"),
        pl.col("ciiu").alias("ciiu_anterior"),
        pl.lit(True).alias("en_anterior"),
    )
    current = candidates.select(
        "expediente", "categoria_referencia", "ciiu", "seleccionada", "motivo_seleccion"
    )
    result = old.join(current, on="expediente", how="full", coalesce=True)
    return result.with_columns(
        pl.when(pl.col("en_anterior").is_null() & pl.col("seleccionada").fill_null(False))
        .then(pl.lit("alta"))
        .when(pl.col("en_anterior").fill_null(False) & ~pl.col("seleccionada").fill_null(False))
        .then(pl.lit("baja"))
        .when(
            pl.col("en_anterior").fill_null(False)
            & (pl.col("categoria_anterior") != pl.col("categoria_referencia"))
        )
        .then(pl.lit("reclasificada"))
        .when(pl.col("en_anterior").fill_null(False))
        .then(pl.lit("permanece"))
        .otherwise(pl.lit("excluida"))
        .alias("resultado"),
        pl.col("motivo_seleccion").fill_null("ausente_ranking_vigente"),
        (~pl.col("ciiu_anterior").eq_missing(pl.col("ciiu"))).alias("cambio_ciiu"),
    ).sort("expediente")


def load_baseline(path: Path | None) -> tuple[pl.DataFrame, dict]:
    source = path or config.DATOS / BASELINE_FILE
    data, location = source.read_bytes(), str(source.resolve())
    frame = pl.read_csv(io.BytesIO(data), infer_schema=False).with_columns(
        pl.col("expediente").cast(pl.Int64), pl.col("ventas").cast(pl.Decimal(38, 6))
    )
    return frame, {"location": location, "sha256": hashlib.sha256(data).hexdigest()}


def raw_bi_rows(path: Path, keys: pl.DataFrame) -> pl.DataFrame:
    return (
        pl.scan_csv(path, infer_schema=False, row_index_name="source_record", row_index_offset=2)
        .filter(pl.col("anio") == "2025")
        .with_columns(pl.col("expediente").cast(pl.Int64))
        .join(keys.select("expediente").lazy(), on="expediente", how="semi")
        .select("expediente", "source_record", "ciiu_n6", "ingresos_ventas")
        .collect(engine="streaming")
    )


def audit_changes(
    comparison: pl.DataFrame,
    baseline: pl.DataFrame,
    ranking: pl.DataFrame,
    bi: pl.DataFrame,
    raw: pl.DataFrame,
    previous_raw: pl.DataFrame,
) -> pl.DataFrame:
    """Validate each delta against raw edition tokens, without causal speculation."""
    changes = comparison.filter(pl.col("resultado").is_in(["alta", "baja", "reclasificada"]))
    keys = changes.select("expediente")
    raw = raw.join(keys, on="expediente", how="semi")
    if raw["expediente"].n_unique() != raw.height:
        raise ValueError("Diferencias con claves duplicadas en Bronze BI")
    if previous_raw["expediente"].n_unique() != previous_raw.height:
        raise ValueError("Edición anterior BI con claves duplicadas en las diferencias")
    audit = (
        changes.join(
            bi.select("expediente", pl.col("ventas").alias("ventas_bi")),
            on="expediente",
            how="left",
            validate="1:1",
        )
        .join(
            baseline.select("expediente", pl.col("ventas").alias("ventas_cohorte_anterior")),
            on="expediente",
            how="left",
            validate="1:1",
        )
        .join(
            ranking.select(
                "expediente",
                pl.col("ventas").alias("ventas_ranking"),
                pl.col("ciiu").alias("ciiu_ranking"),
            ),
            on="expediente",
            how="left",
            validate="1:1",
        )
        .join(
            raw.rename(
                {
                    "source_record": "registro_bronze",
                    "ciiu_n6": "ciiu_bronze",
                    "ingresos_ventas": "ventas_bronze_original",
                }
            ),
            on="expediente",
            how="left",
            validate="1:1",
        )
        .join(
            previous_raw.rename(
                {
                    "source_record": "registro_bi_anterior",
                    "ciiu_n6": "ciiu_bi_anterior",
                    "ingresos_ventas": "ventas_bi_anterior_original",
                }
            ),
            on="expediente",
            how="left",
            validate="1:1",
        )
    )
    return audit.with_columns(
        pl.col("registro_bi_anterior").is_not_null().alias("en_edicion_bi_anterior"),
        (
            pl.col("registro_bronze").is_not_null()
            & pl.col("ciiu").eq_missing(pl.col("ciiu_bronze"))
            & pl.col("ventas_bi").eq_missing(
                pl.col("ventas_bronze_original").cast(pl.Decimal(38, 6), strict=False)
            )
        ).alias("validada_con_bronze"),
        (~pl.col("ciiu").eq_missing(pl.col("ciiu_ranking"))).alias("difiere_ciiu_ranking"),
        (~pl.col("ventas_bi").eq_missing(pl.col("ventas_ranking"))).alias("difiere_ventas_ranking"),
        (
            ~pl.col("ciiu").eq_missing(pl.col("ciiu_bi_anterior"))
            | ~pl.col("ventas_bi").eq_missing(
                pl.col("ventas_bi_anterior_original").cast(pl.Decimal(38, 6), strict=False)
            )
        ).alias("difiere_edicion_bi_anterior"),
    ).sort("expediente")


def select_cohort(baseline: Path | None = None, destination: Path = DESTINO) -> dict:
    """Materialize approved BI cohort and compact historical membership reference."""
    from etl.pipeline.historical import attributes

    if destination.resolve().is_relative_to(
        config.CRUDO.resolve()
    ) or destination.resolve().is_relative_to(PLATA_HISTORICO.resolve()):
        raise ValueError("Elija un destino fuera de Bronze y Plata histórico")
    previous, baseline_reference = load_baseline(baseline)
    original_criteria = classify(previous)
    if (
        not original_criteria["seleccionada"].all()
        or original_criteria.filter(pl.col("grupo") != pl.col("categoria_referencia")).height
    ):
        raise ValueError("La cohorte anterior no reproduce los criterios originales")
    folder = PLATA_HISTORICO / "scvs/atributos"
    source = folder / "bi_ranking.parquet"
    bi = (
        pl.scan_parquet(source)
        .filter(pl.col("anio") == 2025)
        .select(
            "expediente",
            "anio",
            pl.col("ciiu_n6").alias("ciiu"),
            pl.col("ingresos_ventas").alias("ventas"),
        )
        .collect()
    )
    candidates = classify(bi)
    comparison = reconcile(candidates, previous)
    ranking = pl.read_parquet(PLATA_HISTORICO / "scvs/rankings/2025/ranking.parquet")
    changes = comparison.filter(pl.col("resultado").is_in(["alta", "baja", "reclasificada"]))
    raw_path, editions = attributes._canonical("bi_ranking")
    prior_path = editions[sorted(editions)[-1]] if editions else None
    raw = raw_bi_rows(raw_path, changes)
    prior = raw_bi_rows(prior_path, changes) if prior_path else raw.clear()
    audit = audit_changes(comparison, previous, ranking, candidates, raw, prior)
    if not audit["validada_con_bronze"].all():
        raise ValueError("Diferencias no verificadas contra Bronze; no se adopta la cohorte")
    selected = candidates.filter(pl.col("seleccionada"))
    directory = pl.read_parquet(folder / "bi_compania.parquet").select(
        "expediente", "nombre", pl.col("ruc").alias("ruc_referencia")
    )
    audit = audit.join(directory, on="expediente", how="left", validate="1:1")
    selected = selected.join(directory, on="expediente", how="left", validate="1:1")
    catalog = pl.read_parquet(folder / "bi_ciiu.parquet").select(pl.col("ciiu").str.strip_chars())
    if selected.join(catalog, on="ciiu", how="anti").height:
        raise ValueError("CIIU seleccionado sin correspondencia en catálogo oficial")
    edition = json.loads(source.with_name("resumen.json").read_text())["bi_ranking"][
        "edicion_vigente"
    ]
    if edition != raw_path.stem.removeprefix("bi_ranking_"):
        raise ValueError("Edición Plata y Bronze BI no coinciden")
    provenance = {
        "reference_year": 2025,
        "source": str(source),
        "source_sha256": sha256_archivo(source),
        "bronze_source": str(raw_path),
        "bronze_sha256": sha256_archivo(raw_path),
        "previous_bi_edition": str(prior_path) if prior_path else None,
        "previous_bi_sha256": sha256_archivo(prior_path) if prior_path else None,
        "ranking_reference": {
            "source": str(PLATA_HISTORICO / "scvs/rankings/2025/ranking.parquet"),
            "sha256": sha256_archivo(PLATA_HISTORICO / "scvs/rankings/2025/ranking.parquet"),
        },
        "directory_reference": {
            "source": str(folder / "bi_compania.parquet"),
            "sha256": sha256_archivo(folder / "bi_compania.parquet"),
        },
        "ciiu_catalog_reference": {
            "source": str(folder / "bi_ciiu.parquet"),
            "sha256": sha256_archivo(folder / "bi_ciiu.parquet"),
        },
        "baseline": baseline_reference,
        "edition": edition,
        "criteria": "all TEC J61/J62/J63/J582; G/C/M/K ventas > 1000000",
        "identity_link": (
            "expediente SCVS; RUC del directorio es referencia actual, no atributo histórico"
        ),
        "status": "approved_bi_reference_with_validated_deltas",
    }
    write_parquet(selected.sort("expediente"), destination / "empresas.parquet", provenance)
    # Membership only: original measures remain referenced in Git, never copied wholesale.
    write_parquet(
        previous.select("expediente", "grupo", "ciiu"),
        destination / "cohorte_anterior.parquet",
        baseline_reference,
    )
    write_parquet(comparison, destination / "conciliacion.parquet", provenance)
    write_parquet(audit, destination / "diferencias_validadas.parquet", provenance)
    summary = {
        "estado": provenance["status"],
        "anterior": previous.height,
        "seleccionadas": selected.height,
        "diferencias_validadas": audit.height,
        "categorias": selected.group_by("categoria_referencia")
        .len()
        .sort("categoria_referencia")
        .to_dicts(),
        "conciliacion": comparison.group_by("resultado", "motivo_seleccion")
        .len()
        .sort("resultado", "motivo_seleccion")
        .to_dicts(),
        "sin_ruc_referencia": selected["ruc_referencia"].null_count(),
        "criterios_originales_reproducidos": True,
        "diferencias_con_edicion_bi_anterior": int(audit["difiere_edicion_bi_anterior"].sum()),
        "provenance": provenance,
    }
    guardar_json(destination / "resumen.json", summary)
    return summary
