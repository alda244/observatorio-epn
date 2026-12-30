"""Comprobaciones de lectura sobre las salidas existentes de los DAG manuales."""

import json
from pathlib import Path

from pyarrow.parquet import ParquetFile

from etl import config
from etl.common import sha256_archivo


def check_rows(path: Path, expected: int) -> int:
    actual = ParquetFile(path).metadata.num_rows
    if actual != expected:
        raise ValueError(f"Conteo discrepante para {path.name}: {actual} / {expected}")
    return actual


def verify_existing(product: str) -> dict:
    silver = config.PLATA / "historico"
    if product == "inec":
        root = silver / "inec/reem"
        report = json.loads((root / "resumen.json").read_text())
        counts = {
            row["periodo"]: check_rows(root / (row["periodo"] + ".parquet"), row["rows_accepted"])
            for group in report.values()
            for row in group.values()
            if row["periodo"] != "empresas_2006_2011"
        }
        if set(counts) != {"empresas_2012_2024", "empresas_2025", "establecimientos_2025"}:
            raise ValueError("Cobertura REEM incompleta")
        tables = root.parent / "reem_tabulados"
        summary = json.loads((tables / "resumen.json").read_text())
        counts["cuadros"] = check_rows(tables / "cuadros.parquet", summary["filas_totales"])
        counts["indice"] = check_rows(tables / "indice.parquet", summary["cuadros_en_indice"])
        return counts
    if product == "cohorte":
        root = config.DATOS / "seleccion/historico"
        report = json.loads((root / "resumen.json").read_text())
        cohort = root.parent / "cohorte/empresas.parquet"
        if sha256_archivo(cohort) != report["cohort_sha256"] or not report["sources"]:
            raise ValueError("Cohorte incompatible con recuperación")
        rows = check_rows(cohort, report["cohort_rows"])
        for source in report["sources"]:
            path = root / Path(source["output"]).relative_to("datos/seleccion/historico")
            if sha256_archivo(path) != source["output_sha256"]:
                raise ValueError(f"Hash de recuperación distinto en {path.name}")
            check_rows(path, source["rows"])
        return {"empresas": rows, "archivos": len(report["sources"])}
    if product == "bce":
        from sqlalchemy import create_engine, text

        from etl.fuentes.bce_pib import annual_rows

        expected = annual_rows(config.CRUDO / "bce/cuentas_nacionales")
        with create_engine(config.database_url()).connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            actual = connection.execute(
                text("SELECT anio,millones_usd,metodo,fuentes FROM v_bce_pib_anual ORDER BY anio")
            ).all()
        if actual != [
            (r["anio"], r["millones_usd"], r["metodo"], json.loads(r["fuentes"])) for r in expected
        ]:
            raise ValueError("PIB distinto entre los libros originales y la vista SQL")
        return {"anios": len(actual), "pib_2025": str(actual[-1][1])}
    raise ValueError("Producto no reconocido")
