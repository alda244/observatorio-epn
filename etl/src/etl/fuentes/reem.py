"""Microdatos INEC REEM (empresas 2006-2025, establecimientos 2025) -> Plata.

Los archivos de 2012-2024 (6.1 GB) y 2025 (2.0 GB + 0.9 GB de
establecimientos, UTF-16LE) no se cargan completos en memoria: se procesan
con el motor "streaming" de Polars (`scan_csv` + `sink_parquet`), y el
archivo 2025 solo se transcodifica a UTF-8 en un escenario temporal que se
borra al terminar -- no se deja una copia redundante del crudo.

`id_empresa` es el identificador anonimizado del INEC (11 caracteres, no es
el RUC de la SCVS): se conserva como texto, nunca se castea a numero, y este
modulo nunca lo cruza con `expediente`/`ruc` de SCVS -- la auditoria de la
metodologia REEM confirmo que no son el mismo espacio de identificadores.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from etl.common import guardar_json, log
from etl.pipeline.historical.shared import CRUDO_INEC, PLATA_HISTORICO, money_expr

DESTINO = PLATA_HISTORICO / "inec" / "reem"
SCRATCH = DESTINO / "_scratch_utf8"
REEM = CRUDO_INEC / "reem" / "microdatos"

MONEY_COLS = {
    "ventas_totales",
    "ventas_nacionales",
    "exportaciones_netas",
    "ventas_rimpe",
    "ventas_totales_rimpe",
    "importaciones",
    "exportaciones",
    "remuneraciones",
    "remuneraciones_hombres",
    "remuneraciones_mujeres",
}

EMPRESAS_PERIODOS = {
    "2006_2011": REEM / "empresas" / "2006_2011" / "EMPRESAS_periodo_2006_2011.csv",
    "2012_2024": REEM / "empresas" / "2012_2024" / "EMPRESAS_periodo_2012_2024.csv",
    "2025": REEM / "empresas" / "2025" / "EMPRESAS_periodo_2025.csv",
}
ESTABLECIMIENTOS_PERIODOS = {
    "2025": REEM / "establecimientos" / "2025" / "ESTABLECIMIENTOS_2025.csv",
}


@dataclass
class ResourceResult:
    periodo: str
    rows_in: int
    rows_accepted: int
    rows_rejected: int
    claves_duplicadas: int
    nulos_dinero: dict = field(default_factory=dict)


def _is_utf16(path: Path) -> bool:
    salida = subprocess.run(["file", "-b", str(path)], capture_output=True, text=True, check=True)
    return "UTF-16" in salida.stdout


def _ensure_utf8(path: Path) -> tuple[Path, bool]:
    """Transcodifica UTF-16LE -> UTF-8 a un escenario temporal; no toca el crudo."""
    if not _is_utf16(path):
        return path, False
    SCRATCH.mkdir(parents=True, exist_ok=True)
    destino = SCRATCH / (path.stem + "_utf8.csv")
    with open(path, "rb") as origen, open(destino, "wb") as salida:
        subprocess.run(
            ["iconv", "-f", "UTF-16LE", "-t", "UTF-8"], stdin=origen, stdout=salida, check=True
        )
    return destino, True


def _lazy_frame(path: Path) -> pl.LazyFrame:
    lf = pl.scan_csv(path, separator=";", infer_schema=False, quote_char='"', encoding="utf8")
    primera = lf.collect_schema().names()[0]
    if primera != primera.lstrip("﻿"):
        lf = lf.rename({primera: primera.lstrip("﻿")})
    return lf


def _clean_lazy(lf: pl.LazyFrame, *, id_cols: tuple[str, ...]) -> pl.LazyFrame:
    columnas = lf.collect_schema().names()
    tiene_anio = "anio" in columnas
    money_cols = [c for c in MONEY_COLS if c in columnas]
    count_cols = [c for c in columnas if c.startswith(("plazas", "empleo"))]
    casts = [money_expr(c).alias(c) for c in money_cols] + [
        pl.col(c)
        .str.strip_chars()
        .str.replace(",", ".", literal=True)
        .cast(pl.Float64, strict=False)
        .alias(c)
        for c in count_cols
    ]
    if tiene_anio:
        casts.append(pl.col("anio").cast(pl.Int64, strict=False))
    lf = lf.with_columns(*casts)
    bad_identity = pl.any_horizontal(
        *(
            pl.col(c).is_null() | (pl.col(c).cast(pl.String).str.strip_chars() == "")
            for c in id_cols
        )
    )
    if tiene_anio:
        bad_identity = bad_identity | pl.col("anio").is_null()
    return lf.with_columns(bad_identity.alias("identidad_invalida")), money_cols


def clean_resource(path: Path, periodo: str, *, id_cols: tuple[str, ...]) -> ResourceResult:
    real_path, es_temporal = _ensure_utf8(path)
    try:
        lf = _lazy_frame(real_path)
        lf, money_cols = _clean_lazy(lf, id_cols=id_cols)

        rows_in = lf.select(pl.len()).collect(engine="streaming").item()
        clave = list(id_cols) + (["anio"] if "anio" in lf.collect_schema().names() else [])
        duplicadas = (
            lf.group_by(clave)
            .len()
            .filter(pl.col("len") > 1)
            .select(pl.len())
            .collect(engine="streaming")
            .item()
        )
        nulos = {
            c: lf.select(pl.col(c).null_count()).collect(engine="streaming").item()
            for c in money_cols
        }

        rejected = lf.filter(pl.col("identidad_invalida"))
        rows_rejected = rejected.select(pl.len()).collect(engine="streaming").item()
        if rows_rejected:
            rejected.drop("identidad_invalida").collect(engine="streaming").write_parquet(
                DESTINO / f"{periodo}_rechazados.parquet", compression="zstd"
            )
        accepted = lf.filter(~pl.col("identidad_invalida")).drop("identidad_invalida")
        destino = DESTINO / f"{periodo}.parquet"
        destino.parent.mkdir(parents=True, exist_ok=True)
        accepted.sink_parquet(destino, compression="zstd", engine="streaming")

        return ResourceResult(
            periodo=periodo,
            rows_in=rows_in,
            rows_accepted=rows_in - rows_rejected,
            rows_rejected=rows_rejected,
            claves_duplicadas=duplicadas,
            nulos_dinero=nulos,
        )
    finally:
        if es_temporal:
            real_path.unlink(missing_ok=True)


def run() -> dict:
    resultados = {"empresas": {}, "establecimientos": {}}
    for periodo, path in EMPRESAS_PERIODOS.items():
        result = clean_resource(path, f"empresas_{periodo}", id_cols=("id_empresa",))
        resultados["empresas"][periodo] = result.__dict__
        log.info(
            "reem empresas %s: %s filas -> %s en plata, %s rechazadas",
            periodo,
            result.rows_in,
            result.rows_accepted,
            result.rows_rejected,
        )
    for periodo, path in ESTABLECIMIENTOS_PERIODOS.items():
        result = clean_resource(
            path, f"establecimientos_{periodo}", id_cols=("id_empresa", "id_unidad_local")
        )
        resultados["establecimientos"][periodo] = result.__dict__
        log.info(
            "reem establecimientos %s: %s filas -> %s en plata, %s rechazadas",
            periodo,
            result.rows_in,
            result.rows_accepted,
            result.rows_rejected,
        )
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    guardar_json(DESTINO / "resumen.json", resultados)
    return resultados


if __name__ == "__main__":
    run()
