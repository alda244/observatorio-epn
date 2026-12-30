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

import csv
import hashlib
import json
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from zipfile import ZipFile

import polars as pl
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from etl.common import guardar_json, log
from etl.procesamiento.shared import CRUDO_INEC, PLATA_HISTORICO, money_expr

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


# El original oficial es un ZIP de tres niveles. Se lee en streaming y los CSV nunca se conservan:
# (ZIP interno, ZIP por período, CSV) por recurso. La huella de origen sigue siendo la del CSV.
ORIGINAL = CRUDO_INEC / "reem" / "originales" / "DATOS_ABIERTOS_REEM_2025.zip"
ORIGINAL_ROOT = "DATOS_ABIERTOS_REEM_2025/"
ORIGINAL_MEMBERS = {
    "empresas_2006_2011": (
        "BDD_DATOS_ABIERTO_EMPRESAS.zip",
        "EMPRESAS_periodo_2006_2011.zip",
        "EMPRESAS_periodo_2006_2011.csv",
    ),
    "empresas_2012_2024": (
        "BDD_DATOS_ABIERTO_EMPRESAS.zip",
        "EMPRESAS_periodo_2012_2024.zip",
        "EMPRESAS_periodo_2012_2024.csv",
    ),
    "empresas_2025": (
        "BDD_DATOS_ABIERTO_EMPRESAS.zip",
        "EMPRESAS_periodo_2025.zip",
        "EMPRESAS_periodo_2025.csv",
    ),
    "establecimientos_2025": (
        "BDD_DATOS_ABIERTOS_ESTABLECIMIENTOS.zip",
        "ESTABLECIMIENTOS_2025.zip",
        "ESTABLECIMIENTOS_2025.csv",
    ),
}
STAGE_BLOCK = 1 << 26


@dataclass
class ResourceResult:
    periodo: str
    rows_in: int
    rows_accepted: int
    rows_rejected: int
    claves_duplicadas: int
    nulos_dinero: dict = field(default_factory=dict)


def _is_utf16(path: Path) -> bool:
    with path.open("rb") as source:
        return source.read(2) == b"\xff\xfe"


def _ensure_utf8(path: Path) -> tuple[Path, bool]:
    """Transcodifica UTF-16LE -> UTF-8 a un escenario temporal; no toca el crudo."""
    if not _is_utf16(path):
        return path, False
    SCRATCH.mkdir(parents=True, exist_ok=True)
    destino = SCRATCH / (path.stem + "_utf8.csv")
    if shutil.disk_usage(SCRATCH).free < path.stat().st_size * 2:
        raise OSError("Espacio insuficiente para transcodificar REEM")
    with (
        path.open(encoding="utf-16", newline="") as source,
        destino.open("w", encoding="utf8", newline="") as output,
    ):
        shutil.copyfileobj(source, output, 1024 * 1024)
    return destino, True


def _spill(source, destination: Path) -> Path:
    with source as stream, destination.open("wb") as output:
        shutil.copyfileobj(stream, output, 1 << 20)
    return destination


@contextmanager
def original_csv(resource: str, original: Path | None = None):
    """Abre el CSV de un recurso dentro del ZIP original, sin dejar copias del CSV.

    Cada nivel se extrae a un temporal que se borra al salir y que ocupa como máximo el tamaño
    del ZIP interno (0,65 GB) más el del ZIP del período (0,45 GB)."""
    inner_name, leaf_name, csv_name = ORIGINAL_MEMBERS[resource]
    original = original or ORIGINAL
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with ZipFile(original) as outer, tempfile.TemporaryDirectory(dir=SCRATCH) as folder:
        work = Path(folder)
        info = outer.getinfo(ORIGINAL_ROOT + inner_name)
        if shutil.disk_usage(work).free < info.file_size * 2:
            raise OSError("Espacio insuficiente para leer el ZIP original de REEM")
        inner_path = _spill(outer.open(info), work / "inner.zip")
        with ZipFile(inner_path) as inner:
            member = next(n for n in inner.namelist() if n.rsplit("/", 1)[-1] == leaf_name)
            leaf_path = _spill(inner.open(member), work / "leaf.zip")
        inner_path.unlink()
        with ZipFile(leaf_path) as leaf, leaf.open(csv_name) as stream:
            yield stream


def csv_digest(stream) -> str:
    return hashlib.file_digest(stream, "sha256").hexdigest()


def stage_parquet(stream, destination: Path) -> Path:
    """CSV en streaming -> Parquet con todas las columnas como texto y vacío como nulo.

    Equivale a `scan_csv(infer_schema=False)`. UTF-16LE y el BOM de UTF-8 se resuelven aquí."""
    head = stream.peek(1 << 16)[: 1 << 16]
    encoding = "utf-16" if head[:2] == b"\xff\xfe" else "utf-8-sig"
    first_line = head.decode(encoding, errors="replace").splitlines()[0]
    names = next(csv.reader([first_line], delimiter=";", quotechar='"'))
    reader = pacsv.open_csv(
        stream,
        read_options=pacsv.ReadOptions(block_size=STAGE_BLOCK, encoding=encoding),
        parse_options=pacsv.ParseOptions(delimiter=";", quote_char='"', newlines_in_values=True),
        convert_options=pacsv.ConvertOptions(
            column_types={name: pa.string() for name in names},
            null_values=[""],
            strings_can_be_null=True,
            quoted_strings_can_be_null=False,  # "" entrecomillado sigue siendo texto vacío
        ),
    )
    schema = pa.schema([pa.field(f.name.lstrip("\ufeff"), pa.string()) for f in reader.schema])
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".partial")
    with pq.ParquetWriter(temporary, schema, compression="zstd") as writer:
        for batch in reader:
            writer.write_batch(pa.RecordBatch.from_arrays(batch.columns, schema=schema))
    temporary.replace(destination)
    return destination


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
    """Limpia un recurso. Lee el ZIP original en streaming y usa el CSV solo si falta el ZIP."""
    DESTINO.mkdir(parents=True, exist_ok=True)
    destino = DESTINO / f"{periodo}.parquet"
    checkpoint = destino.with_suffix(".json")
    streamed = periodo in ORIGINAL_MEMBERS and ORIGINAL.is_file()
    if streamed:
        with original_csv(periodo) as stream:
            digest = csv_digest(stream)
    else:
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
    if checkpoint.exists() and destino.exists():
        previous = json.loads(checkpoint.read_text())
        if previous.get("source") == digest and previous.get("version") == 1:
            with destino.open("rb") as artifact:
                if previous["output"] == hashlib.file_digest(artifact, "sha256").hexdigest():
                    return ResourceResult(**previous["result"])
    staged = None
    real_path, es_temporal = path, False
    if streamed:
        staged = SCRATCH / f"{periodo}_texto.parquet"
        with original_csv(periodo) as stream:
            stage_parquet(stream, staged)
    else:
        real_path, es_temporal = _ensure_utf8(path)
    try:
        lf = pl.scan_parquet(staged) if streamed else _lazy_frame(real_path)
        lf, money_cols = _clean_lazy(lf, id_cols=id_cols)
        return _write_resource(lf, money_cols, periodo, id_cols, digest, destino, checkpoint)
    finally:
        if es_temporal:
            real_path.unlink(missing_ok=True)
        if staged is not None:
            staged.unlink(missing_ok=True)


def _write_resource(lf, money_cols, periodo, id_cols, digest, destino, checkpoint):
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
    nulos = (
        lf.select(money_cols).null_count().collect(engine="streaming").row(0, named=True)
        if money_cols
        else {}
    )
    rejected = lf.filter(pl.col("identidad_invalida"))
    rows_rejected = rejected.select(pl.len()).collect(engine="streaming").item()
    if rows_rejected:
        rejected.drop("identidad_invalida").collect(engine="streaming").write_parquet(
            DESTINO / f"{periodo}_rechazados.parquet", compression="zstd"
        )
    accepted = lf.filter(~pl.col("identidad_invalida")).drop("identidad_invalida")
    temporary = destino.with_suffix(".partial")
    accepted.sink_parquet(temporary, compression="zstd", engine="streaming")
    temporary.replace(destino)
    result = ResourceResult(
        periodo=periodo,
        rows_in=rows_in,
        rows_accepted=rows_in - rows_rejected,
        rows_rejected=rows_rejected,
        claves_duplicadas=duplicadas,
        nulos_dinero=nulos,
    )
    with destino.open("rb") as artifact:
        output_hash = hashlib.file_digest(artifact, "sha256").hexdigest()
    temp = checkpoint.with_suffix(".tmp")
    guardar_json(temp, dict(source=digest, output=output_hash, version=1, result=result.__dict__))
    temp.replace(checkpoint)
    return result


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
