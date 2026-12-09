"""Atributos SCVS: bi_ranking, bi_compania, bi_ciiu, bi_segmento -> Plata.

`bi_ranking.csv` es un panel 2008-2025 con razones financieras ya calculadas
por la SCVS; `bi_compania.csv` es el directorio completo de companias (no
solo la cohorte). Ambos recursos tienen dos ediciones (2026-11-11 y
2026-12-05, ver `crudo/scvs/atributos/2025/README` / MANIFEST): se usa la
edicion de diciembre como vigente y se deja un resumen de linaje -- filas
nuevas vs. filas que cambiaron -- en vez de duplicar el silver de la edicion
anterior completa.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

from etl.common import guardar_json, log
from etl.contracts.financial_history import BI_MONEY, RATIO_FORMULAS
from etl.pipeline.historical.shared import CRUDO_SCVS, MONEY, PLATA_HISTORICO, write_parquet

DESTINO = PLATA_HISTORICO / "scvs" / "atributos"
ATRIBUTOS = CRUDO_SCVS / "atributos" / "2025"
RATIOS = tuple(RATIO_FORMULAS)


def _editions(stem: str) -> dict[str, Path]:
    return {p.stem.removeprefix(stem + "_"): p for p in ATRIBUTOS.glob(f"{stem}_*.csv")}


def _canonical(stem: str) -> tuple[Path, dict[str, Path]]:
    editions = _editions(stem)
    latest = sorted(editions)[-1]
    return editions[latest], {d: p for d, p in editions.items() if d != latest}


def _read_all_string(path: Path) -> pl.DataFrame:
    return pl.read_csv(path, infer_schema=False, encoding="utf8-lossy")


def employment_expr(column: str = "n_empleados") -> pl.Expr:
    """Accept integral decimal tokens such as 9.00 without rounding fractions."""
    token = pl.col(column).str.strip_chars()
    return (
        pl.when(token.str.contains(r"^\+?\d+(?:[.,]0+)?$"))
        .then(token.str.replace(r"^\+", "").str.replace(r"[.,]0+$", ""))
        .otherwise(None)
        .cast(pl.Int64, strict=False)
        .alias(column)
    )


def clean_bi_ranking() -> tuple[pl.DataFrame, dict]:
    path, previous_editions = _canonical("bi_ranking")
    raw = _read_all_string(path)
    rows_in = raw.height

    money_cols = [c for c in BI_MONEY if c in raw.columns]
    ratio_cols = [c for c in RATIOS if c in raw.columns]
    frame = raw.with_columns(
        pl.col("anio").cast(pl.Int64, strict=False),
        pl.col("expediente").cast(pl.Int64, strict=False),
        pl.col("posicion_general").cast(pl.Int64, strict=False),
        employment_expr(),
        *(pl.col(c).str.strip_chars().cast(MONEY, strict=False).alias(c) for c in money_cols),
        *(pl.col(c).str.strip_chars().cast(pl.Float64, strict=False).alias(c) for c in ratio_cols),
    )

    exact_duplicate = (
        pl.struct(sorted(frame.columns)).is_duplicated()
        & pl.struct(sorted(frame.columns)).is_first_distinct().not_()
    )
    bad_identity = (
        pl.col("expediente").is_null() | (pl.col("expediente") <= 0) | pl.col("anio").is_null()
    )
    duplicate_key = pl.struct(["anio", "expediente"]).is_duplicated()
    frame = frame.with_columns(
        bad_identity.alias("identidad_invalida"),
        exact_duplicate.alias("duplicado_exacto"),
        duplicate_key.alias("clave_anio_expediente_duplicada"),
    )
    rejected = frame.filter(pl.col("identidad_invalida") | pl.col("duplicado_exacto"))
    accepted = frame.filter(~(pl.col("identidad_invalida") | pl.col("duplicado_exacto"))).drop(
        "identidad_invalida", "duplicado_exacto"
    )

    lineage = _edition_lineage(path, previous_editions, key=("anio", "expediente"))
    quality = {
        "filas_entrada": rows_in,
        "filas_aceptadas": accepted.height,
        "filas_rechazadas": rejected.height,
        "clave_anio_expediente_duplicada": int(accepted["clave_anio_expediente_duplicada"].sum()),
        "nulos_por_columna_dinero": {c: int(accepted[c].null_count()) for c in money_cols},
        "edicion_vigente": path.stem.removeprefix("bi_ranking_"),
        "ediciones_anteriores": lineage,
    }
    write_parquet(
        rejected, DESTINO / "bi_ranking_rechazados.parquet", {"fuente": path.name}
    ) if rejected.height else None
    return accepted.drop("clave_anio_expediente_duplicada"), quality


def clean_bi_compania() -> tuple[pl.DataFrame, dict]:
    path, previous_editions = _canonical("bi_compania")
    raw = _read_all_string(path)
    rows_in = raw.height
    frame = raw.with_columns(
        pl.col("expediente").cast(pl.Int64, strict=False),
        pl.col("nombre").str.strip_chars(),
        pl.col("provincia").str.strip_chars(),
        pl.when(pl.col("ruc").str.strip_chars().str.contains(r"^\d{13}$"))
        .then(pl.col("ruc").str.strip_chars())
        .otherwise(None)
        .alias("ruc"),
        pl.col("ruc").alias("ruc_original"),
    )
    bad_identity = pl.col("expediente").is_null() | (pl.col("expediente") <= 0)
    duplicate_key = pl.col("expediente").is_duplicated()
    frame = frame.with_columns(
        bad_identity.alias("identidad_invalida"), duplicate_key.alias("expediente_duplicado")
    )
    rejected = frame.filter(pl.col("identidad_invalida"))
    accepted = frame.filter(~pl.col("identidad_invalida")).drop("identidad_invalida")

    lineage = _edition_lineage(path, previous_editions, key=("expediente",))
    quality = {
        "filas_entrada": rows_in,
        "filas_aceptadas": accepted.height,
        "filas_rechazadas": rejected.height,
        "expediente_duplicado": int(accepted["expediente_duplicado"].sum()),
        "ruc_formato_invalido": int(
            (accepted["ruc_original"].is_not_null() & accepted["ruc"].is_null()).sum()
        ),
        "edicion_vigente": path.stem.removeprefix("bi_compania_"),
        "ediciones_anteriores": lineage,
    }
    return accepted, quality


def clean_bi_ciiu() -> pl.DataFrame:
    raw = _read_all_string(ATRIBUTOS / "bi_ciiu.csv")
    return raw.with_columns(
        pl.col("ciiu").str.strip_chars(), pl.col("descripcion").str.strip_chars()
    )


def clean_bi_segmento() -> pl.DataFrame:
    raw = _read_all_string(ATRIBUTOS / "bi_segmento.csv")
    return raw.with_columns(
        pl.col("id_segmento").cast(pl.Int64, strict=False), pl.col("segmento").str.strip_chars()
    )


def clean_indicadores_sector() -> pl.DataFrame:
    """Razones financieras promedio por seccion CIIU y anio (nivel sector, no empresa)."""
    raw = _read_all_string(ATRIBUTOS / "indicadores_sector.csv")
    ratio_cols = [c for c in RATIOS if c in raw.columns]
    money_cols = [c for c in BI_MONEY if c in raw.columns]
    return raw.with_columns(
        pl.col("anio").cast(pl.Int64, strict=False),
        pl.col("ciiu_n1").str.strip_chars(),
        pl.col("descripcion").str.strip_chars(),
        *(pl.col(c).str.strip_chars().cast(pl.Float64, strict=False).alias(c) for c in ratio_cols),
        *(pl.col(c).str.strip_chars().cast(MONEY, strict=False).alias(c) for c in money_cols),
    )


def _edition_lineage(
    current: Path, previous_editions: dict[str, Path], *, key: tuple[str, ...]
) -> dict:
    """Filas nuevas vs. filas de clave repetida con algun valor distinto."""
    if not previous_editions:
        return {}
    lineage = {}
    current_frame = _read_all_string(current)
    for date, path in previous_editions.items():
        previous_frame = _read_all_string(path)
        common = sorted(set(current_frame.columns) & set(previous_frame.columns))
        new_keys = current_frame.join(previous_frame.select(key), on=list(key), how="anti").height
        shared = current_frame.join(
            previous_frame.select(common), on=list(key), how="inner", suffix="_anterior"
        )
        changed = 0
        for column in [c for c in common if c not in key]:
            changed += (
                shared.filter(pl.col(column) != pl.col(column + "_anterior")).height
                if column + "_anterior" in shared.columns
                else 0
            )
        lineage[date] = {
            "filas_edicion_anterior": previous_frame.height,
            "filas_nuevas_en_vigente": new_keys,
            "filas_con_clave_repetida_y_algun_valor_distinto": changed,
        }
    return lineage


def run() -> dict:
    bi_ranking, q_ranking = clean_bi_ranking()
    bi_compania, q_compania = clean_bi_compania()
    bi_ciiu = clean_bi_ciiu()
    bi_segmento = clean_bi_segmento()
    indicadores_sector = clean_indicadores_sector()

    write_parquet(bi_ranking, DESTINO / "bi_ranking.parquet", {"fuente": "SCVS bi_ranking.csv"})
    write_parquet(bi_compania, DESTINO / "bi_compania.parquet", {"fuente": "SCVS bi_compania.csv"})
    write_parquet(bi_ciiu, DESTINO / "bi_ciiu.parquet", {"fuente": "SCVS bi_ciiu.csv"})
    write_parquet(bi_segmento, DESTINO / "bi_segmento.parquet", {"fuente": "SCVS bi_segmento.csv"})
    write_parquet(
        indicadores_sector,
        DESTINO / "indicadores_sector.parquet",
        {"fuente": "SCVS indicadores_sector.csv"},
    )

    resumen = {
        "bi_ranking": q_ranking,
        "bi_compania": q_compania,
        "bi_ciiu": {"filas": bi_ciiu.height},
        "bi_segmento": {"filas": bi_segmento.height},
        "indicadores_sector": {"filas": indicadores_sector.height},
    }
    guardar_json(DESTINO / "resumen.json", resumen)
    log.info(
        "atributos: bi_ranking %s filas, bi_compania %s filas, bi_ciiu %s, bi_segmento %s, "
        "indicadores_sector %s",
        bi_ranking.height,
        bi_compania.height,
        bi_ciiu.height,
        bi_segmento.height,
        indicadores_sector.height,
    )
    return resumen


if __name__ == "__main__":
    run()
