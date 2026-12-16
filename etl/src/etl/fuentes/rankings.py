"""Ranking SCVS 2012-2025 completo, capa Plata historica.

Reutiliza las funciones puras de `etl.fuentes.ranking_schema` (separar_ciiu,
quitar_duplicados, marcar_calidad, marcar_no_reportado, separar_descartes,
derivar_tamano, alertar_empleados, ESQUEMA) sin modificarlas: esa logica ya
esta validada por el contrato de produccion 2025. Solo se reemplaza donde
lee -- `config.CRUDO` y el glob a `bi_compania` -- porque esas
rutas apuntaban a la estructura de `crudo/` anterior a la reorganizacion.

El dinero se persiste como Decimal(38,6), no float; todo lo demas (reglas de
calidad, cuarentena, deteccion de columnas no reportadas) es la logica ya
aprobada, ejecutada ahora para los 14 anios en vez de solo 2025.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import polars as pl

from etl.common import guardar_json, log, sha256_archivo
from etl.fuentes import ranking_schema as ranking
from etl.procesamiento.shared import CRUDO_SCVS, PLATA_HISTORICO, write_parquet

ANIOS = tuple(range(2012, 2026))
DESTINO = PLATA_HISTORICO / "scvs" / "rankings"
MONEY_COLUMNS = (
    "activo",
    "patrimonio",
    "ventas",
    "utilidad_antes_impuesto",
    "utilidad_ejercicio",
    "utilidad_neta",
    "ir_causado",
    "ingreso_total",
)


@dataclass
class YearResult:
    year: int
    fecha_corte: str
    rows_in: int
    rows_accepted: int
    rows_rejected: int
    rejection_reasons: dict
    quality: dict = field(default_factory=dict)


def _archivo(year: int) -> Path:
    return CRUDO_SCVS / "rankings" / str(year) / f"ranking_{year}.xlsx"


def _directorio_companias() -> Path | None:
    candidatos = sorted((CRUDO_SCVS / "atributos").glob("*/bi_compania_*.csv"), reverse=True)
    return candidatos[0] if candidatos else None


def leer_crudo(year: int) -> tuple[pd.DataFrame, str]:
    archivo = _archivo(year)
    if not archivo.exists():
        raise FileNotFoundError(f"Falta {archivo}; registrelo en MANIFEST.csv")
    titulo = str(pd.read_excel(archivo, engine="calamine", header=None, nrows=1).iloc[0, 0])
    df = pd.read_excel(archivo, engine="calamine", header=1)
    df.columns = ranking.COLUMNAS_CRUDAS
    return df, titulo.replace("Fecha de corte - ", "").strip()


def agregar_ruc(df: pd.DataFrame) -> pd.DataFrame:
    archivo = _directorio_companias()
    if archivo is None:
        log.warning("Sin directorio de companias (bi_compania): las filas quedan sin RUC")
        return df.assign(ruc_original=pd.NA, ruc_valido=False, ruc=pd.NA)
    directorio = pd.read_csv(archivo, usecols=["expediente", "ruc"], dtype={"ruc": str})
    directorio = directorio.drop_duplicates("expediente").rename(columns={"ruc": "ruc_original"})
    df = df.merge(directorio, on="expediente", how="left")
    limpio = df["ruc_original"].str.strip()
    df["ruc_valido"] = limpio.str.fullmatch(r"\d{13}").fillna(False).astype(bool)
    df["ruc"] = limpio.where(df["ruc_valido"])
    return df


def clean_year(year: int) -> tuple[pd.DataFrame, pd.DataFrame, YearResult]:
    crudo, fecha_corte = leer_crudo(year)
    filas_crudo = len(crudo)

    df = crudo.copy()
    for columna in ranking.TEXTO:
        df[columna] = df[columna].str.strip().str.replace(r"\s+", " ", regex=True)
    df = ranking.separar_ciiu(df)
    df, identicas, conflicto = ranking.quitar_duplicados(df)
    df = ranking.marcar_calidad(df)
    df = ranking.marcar_no_reportado(df)
    df, descartes = ranking.separar_descartes(df)
    df = ranking.derivar_tamano(df)
    df = ranking.alertar_empleados(df)
    df = agregar_ruc(df)

    plata = ranking.ESQUEMA.validate(df, lazy=True).sort_values("posicion").reset_index(drop=True)

    marcas = [
        "sin_posicion_ranking",
        "nueva_en_ranking",
        "sin_ventas",
        "sin_actividad",
        "patrimonio_negativo",
        "revisar_utilidad",
    ]
    quality = {
        "filas_identicas_quitadas": identicas,
        "expedientes_con_conflicto": conflicto,
        "cifras_en_cero_pct": {
            c: round(float((plata[c] == 0).mean() * 100), 2) for c in ranking.CIFRAS
        },
        "no_reportado": {
            "ingreso_total": int(plata["ingreso_total_no_reportado"].sum()),
            "utilidad_neta": int(plata["utilidad_no_reportada"].sum()),
        },
        "marcas": {m: int(plata[m].sum()) for m in marcas},
        "tamano_derivado": plata["tamano_derivado"].value_counts().to_dict(),
        "alerta_empleados": plata["alerta_empleados"]
        .replace("", "sin_alerta")
        .value_counts()
        .to_dict(),
        "sin_ruc_en_directorio": int(plata["ruc_original"].isna().sum()),
        "ruc_formato_invalido": int((plata["ruc_original"].notna() & ~plata["ruc_valido"]).sum()),
    }
    result = YearResult(
        year=year,
        fecha_corte=fecha_corte,
        rows_in=filas_crudo,
        rows_accepted=len(plata),
        rows_rejected=len(descartes),
        rejection_reasons=descartes["motivo_descarte"].value_counts().to_dict()
        if not descartes.empty
        else {},
        quality=quality,
    )
    return plata, descartes, result


def _to_decimal_parquet(plata: pd.DataFrame) -> pl.DataFrame:
    frame = pl.from_pandas(plata)
    casts = [pl.col(c).cast(pl.Decimal(38, 6)) for c in MONEY_COLUMNS if c in frame.columns]
    return frame.with_columns(*casts) if casts else frame


def run() -> list[YearResult]:
    results = []
    for year in ANIOS:
        plata, descartes, result = clean_year(year)
        year_dir = DESTINO / str(year)
        provenance = {
            "fuente": "SCVS ranking anual",
            "anio": year,
            "fecha_corte": result.fecha_corte,
            "archivo": f"scvs/rankings/{year}/ranking_{year}.xlsx",
            "sha256_fuente": sha256_archivo(_archivo(year)),
        }
        write_parquet(_to_decimal_parquet(plata), year_dir / "ranking.parquet", provenance)
        if not descartes.empty:
            write_parquet(
                _to_decimal_parquet(descartes), year_dir / "ranking_rechazados.parquet", provenance
            )
        guardar_json(year_dir / "calidad.json", result_dict(result))
        results.append(result)
        log.info(
            "ranking %s: %s filas crudas -> %s en plata, %s rechazadas",
            year,
            result.rows_in,
            result.rows_accepted,
            result.rows_rejected,
        )
    guardar_json(DESTINO / "resumen.json", {"anios": [result_dict(r) for r in results]})
    return results


def result_dict(result: YearResult) -> dict:
    return {
        "anio": result.year,
        "fecha_corte": result.fecha_corte,
        "filas_crudo": result.rows_in,
        "filas_plata": result.rows_accepted,
        "filas_rechazadas": result.rows_rejected,
        "motivos_rechazo": result.rejection_reasons,
        "calidad": result.quality,
    }


if __name__ == "__main__":
    run()
