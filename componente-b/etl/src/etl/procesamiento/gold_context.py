"""Independent statistical products, gated by source definitions and units."""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl
from python_calamine import CalamineWorkbook

from etl import config
from etl.common import log
from etl.procesamiento.shared import PLATA_HISTORICO, write_parquet


def context_inputs() -> list[Path]:
    files = []
    for name in ("empresas_2012_2024", "empresas_2025", "establecimientos_2025"):
        files.append(PLATA_HISTORICO / "inec/reem" / f"{name}.parquet")
    files.extend(sorted((PLATA_HISTORICO / "inec/reem_tabulados").glob("*.parquet")))
    files.append(PLATA_HISTORICO / "inec/reem_tabulados/resumen.json")
    files.extend(sorted((PLATA_HISTORICO / "bce").glob("*.parquet")))
    files.append(config.CRUDO / "bce/cuentas_nacionales/bam_pib_2018_2024p.xlsx")
    files.extend(
        config.CRUDO / "inec/reem/diccionarios" / name
        for name in (
            "Diccionario variables REEM_2012_2024.xlsx",
            "Diccionario Variables REEM_2025.xlsx",
        )
    )
    return files


def reem_definitions(path: Path, establishments: bool = False) -> dict:
    workbook = CalamineWorkbook.from_path(str(path))
    definitions = {}
    allowed = {"ventas_totales", "remuneraciones", "plazas_equiv", "empleo_equiv"}
    for sheet in workbook.sheet_names:
        if ("ESTABLEC" in sheet.upper()) != establishments:
            continue
        for row in workbook.get_sheet_by_name(sheet).to_python():
            names = [str(v).strip().lower() for v in row]
            name = next((n for n in names if n in allowed), None)
            if not name:
                continue
            text = " ".join(str(v) for v in row)
            if name in {"ventas_totales", "remuneraciones"}:
                if not any(x in text.lower() for x in ("dólares corrientes", "dolares corrientes")):
                    continue
                if any(x in text.lower() for x in ("millones", "miles de")):
                    continue
                unit = "USD_nominal"
            else:
                if "equivalente" not in text.lower():
                    continue
                unit = (
                    "registered_equivalent_jobs"
                    if name == "plazas_equiv"
                    else "registered_equivalent_employment"
                )
            definitions[name] = {
                "unit": unit,
                "definition": text,
                "dictionary": str(path),
                "sheet": sheet,
            }
    return definitions


def aggregate_reem(scan: pl.LazyFrame, definitions: dict, population: str) -> pl.DataFrame:
    schema = scan.collect_schema()
    if "anio" not in schema:
        scan = scan.with_columns(pl.lit(2025, dtype=pl.Int64).alias("anio"))
    scan = scan.filter(pl.col("anio").is_between(2012, 2025))
    keys = [c for c in ("id_empresa", "id_unidad_local") if c in schema]
    if not keys:
        raise ValueError("REEM sin identificadores de su propia población")
    if (
        scan.filter(
            pl.any_horizontal(
                [
                    pl.col(c).is_null() | (pl.col(c).cast(pl.String).str.strip_chars() == "")
                    for c in keys
                ]
            )
        )
        .select(pl.len())
        .collect(engine="streaming")
        .item()
    ):
        raise ValueError("REEM contiene identidades anónimas vacías")
    dimensions = [c for c in ("codigo_seccion", "codigo_provincia") if c in schema]
    metrics = [c for c in definitions if c in schema]
    if any(
        definitions[c]["unit"] == "USD_nominal" and not isinstance(schema[c], pl.Decimal)
        for c in metrics
    ):
        raise ValueError("REEM monetario requiere Decimal de origen, no suma Float64")
    valid = {}
    for c in metrics:
        if schema[c] in (pl.Float32, pl.Float64):
            decimal = pl.col(c).cast(pl.String).cast(pl.Decimal(38, 18), strict=False)
            valid[c] = pl.when(
                pl.col(c).is_finite() & (pl.col(c) >= 0) & (decimal.cast(pl.Float64) == pl.col(c))
            ).then(decimal)
        else:
            valid[c] = pl.col(c)
    output = []
    for level, groups in (("national", ["anio"]), ("section_province", ["anio", *dimensions])):
        if level != "national" and not dimensions:
            continue
        counts = (
            scan.group_by(groups)
            .agg(
                pl.len().alias("rows"),
                pl.struct(keys).n_unique().alias("entities"),
                *[valid[c].count().alias(c + ":n") for c in metrics],
                *[pl.col(c).null_count().alias(c + ":missing") for c in metrics],
                *[
                    pl.when(valid[c].count() > 0)
                    .then(valid[c].sum())
                    .otherwise(None)
                    .alias(c + ":sum")
                    for c in metrics
                ],
            )
            .collect(engine="streaming")
        )
        if level == "national" and counts.filter(pl.col("rows") != pl.col("entities")).height:
            raise ValueError("Duplicados REEM: no sumar medidas de una identidad anual repetida")
        for row in counts.iter_rows(named=True):
            base = {
                "anio": row["anio"],
                "territorio": row.get("codigo_provincia", "NACIONAL"),
                "actividad": row.get("codigo_seccion", "TOTAL"),
                "population": population,
                "aggregation_level": level,
                "source_rows": row["rows"],
            }
            output.append(
                {
                    **base,
                    "variable": "numero_unidades",
                    "unit": "entities",
                    "value_repr": str(row["entities"]),
                    "nonmissing": row["entities"],
                    "missing": 0,
                    "invalid": 0,
                    "precision_basis": "integer_count",
                }
            )
            for name in metrics:
                value = row[name + ":sum"]
                output.append(
                    {
                        **base,
                        "variable": name,
                        "unit": definitions[name]["unit"],
                        "value_repr": str(value) if value is not None else None,
                        "nonmissing": row[name + ":n"],
                        "missing": row[name + ":missing"],
                        "invalid": row["rows"] - row[name + ":n"] - row[name + ":missing"],
                        "precision_basis": "source_float64_decimalized_18dp_verified_roundtrip"
                        if schema[name] in (pl.Float32, pl.Float64)
                        else "source_decimal_sum",
                    }
                )
    return pl.DataFrame(output).sort(
        "aggregation_level", "anio", "actividad", "territorio", "variable"
    )


def materialize_context(stage: Path, provenance: dict) -> dict:
    definitions_report, deferred = {}, []
    for name in ("empresas_2012_2024", "empresas_2025", "establecimientos_2025"):
        log.info("Gold contexto REEM: %s", name)
        source = PLATA_HISTORICO / "inec/reem" / f"{name}.parquet"
        dictionary = (
            config.CRUDO
            / "inec/reem/diccionarios"
            / (
                "Diccionario variables REEM_2012_2024.xlsx"
                if name.endswith("2012_2024")
                else "Diccionario Variables REEM_2025.xlsx"
            )
        )
        definitions = reem_definitions(
            dictionary, establishments=name.startswith("establecimientos")
        )
        missing = (
            {"ventas_totales", "remuneraciones", "plazas_equiv", "empleo_equiv"}
            & set(pl.read_parquet_schema(source))
        ) - set(definitions)
        deferred.extend(
            {
                "source": str(source),
                "variable": field,
                "reason": "unit_or_definition_not_verified_in_dictionary",
            }
            for field in sorted(missing)
        )
        frame = aggregate_reem(
            pl.scan_parquet(source),
            definitions,
            "national_establishments"
            if name.startswith("establecimientos")
            else "national_enterprises",
        )
        write_parquet(
            frame.with_columns(pl.lit(name).alias("edition_product")),
            stage / f"reem_estadistica/{name}.parquet",
            {**provenance, "source": str(source), "definitions": definitions},
        )
        definitions_report[name] = definitions
    tab_source = PLATA_HISTORICO / "inec/reem_tabulados/cuadros.parquet"
    titles = json.loads((tab_source.parent / "resumen.json").read_text())["detalle"]
    tabs = pl.read_parquet(tab_source).with_columns(
        pl.col("cuadro")
        .replace_strict({k: v["titulo"] for k, v in titles.items()}, default=None)
        .alias("definition"),
        pl.lit("official_table_not_additive_to_microdata").alias("population"),
    )
    definition = pl.col("definition").str.to_lowercase()
    tabs = tabs.with_columns(
        pl.when(pl.col("es_porcentaje"))
        .then(pl.lit("published_percent"))
        .when(definition.str.contains("número|numero"))
        .then(pl.lit("published_count"))
        .when(definition.str.contains("dólares corrientes|dolares corrientes"))
        .then(
            pl.when(definition.str.contains("millones"))
            .then(pl.lit("million_USD_nominal"))
            .otherwise(pl.lit("USD_nominal"))
        )
        .otherwise(None)
        .alias("unit")
    ).with_columns(pl.col("unit").is_not_null().alias("unit_verified"))
    tabs = tabs.with_columns(
        (
            pl.col("unit_verified") & pl.col("valor").is_not_null() & pl.col("valor").is_finite()
        ).alias("statistical_eligible")
    )
    write_parquet(
        tabs, stage / "reem_tabulados_oficiales.parquet", {**provenance, "source": str(tab_source)}
    )
    # These nominal units and sheet definitions have source header evidence.
    original = config.CRUDO / "bce/cuentas_nacionales/bam_pib_2018_2024p.xlsx"
    log.info("Gold contexto BCE: hojas nominales verificadas")
    workbook = CalamineWorkbook.from_path(str(original))
    verified_sheets = set()
    for sheet in ("PIB_Gasto_Corriente", "PIB Producción_Corriente", "PIB Ingreso_Corriente"):
        rows = workbook.get_sheet_by_name(sheet).to_python()
        if any("millones de usd" in str(v).lower() for row in rows[:3] for v in row):
            verified_sheets.add(sheet)
    retro_source = PLATA_HISTORICO / "bce" / "retropolacion_1965_2024p.parquet"
    retro_original = config.CRUDO / "bce/cuentas_nacionales/retropolacion_1965_2024p.xlsx"
    retro_sheet = "Retro PIB nominal"
    retro_extension = None
    if retro_original.is_file():
        index_rows = (
            CalamineWorkbook.from_path(str(retro_original)).get_sheet_by_name("Indice").to_python()
        )
        index_text = " ".join(str(v).lower() for row in index_rows for v in row if v)
        if "producto interno bruto" in index_text and "millones de usd" in index_text:
            retro_extension = retro_sheet
        else:
            deferred.append(
                {
                    "source": str(retro_source),
                    "sheet": retro_sheet,
                    "reason": "unit_not_verified_in_indice_sheet",
                }
            )
    for source in sorted((PLATA_HISTORICO / "bce").glob("*.parquet")):
        if source.stem not in ("bam_pib_2018_2024p", "retropolacion_1965_2024p"):
            deferred.append(
                {
                    "source": str(source),
                    "reason": "unit_price_basis_or_activity_bridge_pending",
                    "action": "retain_persistent_source_reference",
                }
            )
            continue
        frame = pl.read_parquet(source).with_row_index("source_record")
        if source.stem == "retropolacion_1965_2024p":
            if retro_extension is None:
                continue
            selected = (
                frame.filter(pl.col("hoja") == retro_extension)
                .rename({"serie": "Variable"})
                .with_columns(
                    pl.col("periodo").str.extract(r"^(\d{4})", 1).cast(pl.Int64).alias("anio"),
                    pl.lit("million_USD_nominal").alias("unit"),
                    pl.lit("current_prices").alias("price_basis"),
                    pl.lit("national_accounts").alias("population"),
                )
            )
            # bam_pib_2018_2024p stays canonical for 2018-2025; retropolacion only fills
            # the 2012-2017 gap it has and bam_pib does not (verified equal on overlap:
            # both report 107478.961/107595.83/... for 2018-2024, same BCE nominal PIB).
            selected = selected.filter(pl.col("anio").is_between(2012, 2017))
            other = set(frame["hoja"].unique().to_list()) - {retro_extension}
            defer_reason = "price_basis_or_frequency_not_approved_for_nominal_product"
        else:
            selected = frame.filter(pl.col("hoja").is_in(verified_sheets)).with_columns(
                pl.col("periodo").str.extract(r"^(\d{4})", 1).cast(pl.Int64).alias("anio"),
                pl.lit("million_USD_nominal").alias("unit"),
                pl.lit("current_prices").alias("price_basis"),
                pl.lit("national_accounts").alias("population"),
            )
            selected = selected.filter(pl.col("anio").is_between(2012, 2025))
            other = set(frame["hoja"].unique().to_list()) - verified_sheets
            defer_reason = "price_basis_not_approved_for_nominal_product"
        # `hoja` alone identifies the source file unambiguously ("Retro PIB nominal" only
        # exists in retropolacion_1965_2024p.xlsx); no extra column needed, so the Gold
        # schema fixed by the applied 0016 migration does not have to change.
        selected = selected.with_columns(
            pl.concat_str("hoja", "Variable", separator="|").alias("series_id")
        ).with_columns(
            pl.struct("series_id", "periodo").is_duplicated().alias("series_key_ambiguous")
        )
        selected = selected.with_columns(
            (
                ~pl.col("series_key_ambiguous")
                & pl.col("series_id").is_not_null()
                & pl.col("valor").is_not_null()
            ).alias("statistical_eligible")
        )
        destination = stage / "bce_serie/pib_nominal.parquet"
        if source.stem == "retropolacion_1965_2024p" and destination.is_file():
            selected = pl.concat([pl.read_parquet(destination), selected], how="vertical_relaxed")
        write_parquet(
            selected,
            destination,
            {
                **provenance,
                "source": str(source),
                "unit_evidence": str(
                    original if source.stem != "retropolacion_1965_2024p" else retro_original
                ),
                "aggregation": "none; published totals and components remain separate",
            },
        )
        deferred.extend(
            {"source": str(source), "sheet": s, "reason": defer_reason} for s in sorted(other)
        )
    return {
        "enabled": True,
        "reem_definitions": definitions_report,
        "bce_verified_sheets": sorted(verified_sheets),
        "bce_retropolacion_extension": retro_extension,
        "deferred_context": deferred,
        "identity_join_with_scvs": False,
        "real_company_amounts_generated": False,
    }
