"""Comandos de la serie de ventas y compras del formulario 104 (SRI)."""

import csv
import json
import shutil
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated

import typer

from etl import config
from etl.common import sha256_archivo

BRONZE = config.CRUDO / "sri/ventas"
SILVER = config.PLATA / "historico/sri/ventas"
DICTIONARY_URL = (
    "https://www.sri.gob.ec/o/sri-portlet-biblioteca-alfresco-internet/descargar/"
    "1e06937a-4286-4835-bc5c-69c266713530/SRI_Diccionario_Ventas.xlsx"
)
DATASET_PAGE = "https://www.sri.gob.ec/datasets"
GUIDE_URL = (
    "https://www.sri.gob.ec/o/sri-portlet-biblioteca-alfresco-internet/descargar/"
    "e084fae5-9677-450c-8161-21e7c3a9f65b/Gu%C3%ADa%20para%20el%20llenado%20del%20"
    "Formulario%20Impuesto%20al%20Valor%20Agregado%20IVA.PDF"
)
CATALOG = "https://www.datosabiertos.gob.ec/dataset/ventas_compras-{year}"
ATTRIBUTION = "Fuente: Servicio de Rentas Internas (SRI). Procesado por el Observatorio EPN."
LICENSE = "Creative Commons Attribution (catálogo nacional; versión no especificada)"
# Licencia por año verificada el 26-12-2026 en el catálogo nacional (package_show de cada ficha
# ventas_compras-AAAA) y correspondencia de la URL del CSV con la página del SRI: iguales en los
# diez años. La ficha de 2021 no declara licencia: ese año no se habilita para redistribución.
CATALOG_LICENSES = {
    year: "cc-by" for year in (2017, 2018, 2019, 2020, 2022, 2023, 2024, 2025, 2026)
}
CATALOG_LICENSES[2021] = None
# Referencias externas de la Cámara de Comercio de Quito (CCQ), en millones de USD redondeados.
# Se usan solo para contrastar; no se redistribuyen ni ajustan las cifras del SRI.
CCQ_BULLETIN = (
    "https://storageccqcv.blob.core.windows.net/proyecto-comex/ArchivosDocumentos/"
    "A85B64DAAAC34704A6DD71366AE10FD7.pdf"
)
CCQ_DEFINITION = (
    "«Incluye ventas locales gravadas al 12% y 0%, sin incluir exportaciones.» «A partir de "
    "abril 2024, ventas locales gravadas al 15%.» (boletín de septiembre de 2025, notas)"
)
CCQ_REFERENCES = [
    *[{"fuente": "CCQ Analytics, visor Power BI", "corte": "observado el 2026-12-25",
       "anio": y, "hasta_mes": 12, "millones": m} for y, m in ((2024, 208433), (2025, 227208))],
    *[{"fuente": "Boletín CCQ de ventas, septiembre de 2025", "corte": "boletín de 2025-09",
       "url": CCQ_BULLETIN, "anio": y, "hasta_mes": 9, "millones": m}
      for y, m in ((2021, 120381), (2022, 139012), (2023, 146413), (2024, 146022),
                   (2025, 156951))],
    *[{"fuente": "Boletín CCQ de ventas, septiembre de 2025 (serie anual)",
       "corte": "boletín de 2025-09", "url": CCQ_BULLETIN, "anio": y, "hasta_mes": 12,
       "millones": m}
      for y, m in ((2021, 173389), (2022, 198164), (2023, 207759), (2024, 208153))],
]  # fmt: skip
# Enero–septiembre del boletín por cantón (con su provincia, para no confundir homónimos) y por
# sección CIIU (los títulos del boletín coinciden con las secciones A–U).
CCQ_CANTONS = {
    ("PICHINCHA", "QUITO"): (53273, 55272),
    ("GUAYAS", "GUAYAQUIL"): (37678, 40582),
    ("AZUAY", "CUENCA"): (6030, 6725),
    ("TUNGURAHUA", "AMBATO"): (2776, 3073),
    ("EL ORO", "MACHALA"): (2334, 2703),
    ("MANABI", "MANTA"): (1768, 2008),
}
CCQ_SECTORS = {
    "G": (65177, 70903), "C": (20287, 21143), "A": (10238, 12095), "H": (8096, 8601),
    "M": (6250, 6603), "K": (4912, 5188), "F": (3879, 4130), "B": (3857, 3256),
    "J": (3442, 3462), "D": (3240, 3324), "Q": (3118, 3542), "N": (2903, 3118),
    "I": (2340, 2564), "L": (2260, 2315), "P": (2098, 2250), "S": (1911, 2239),
    "E": (809, 827), "O": (798, 902), "R": (386, 466),
}  # fmt: skip
ROUNDING = Decimal("500000")  # medio millón: tolerancia del redondeo de la CCQ


def external_contrast(by_year: dict[int, list[dict]]) -> dict:
    """Cuatro definiciones frente a cada referencia de la CCQ, más el desglose del boletín."""
    from etl.fuentes.sri_ventas import SCALE, definition_totals

    def usd(value: int) -> Decimal:
        return Decimal(value) / SCALE

    def compare(ours: Decimal, millions: int) -> dict:
        external = Decimal(millions) * 1_000_000
        difference = ours - external
        return {
            "observatorio_usd": str(ours),
            "diferencia_usd": str(difference),
            "diferencia_pct": str((difference / external * 100).quantize(Decimal("0.001"))),
            "clase": "dentro del redondeo" if abs(difference) <= ROUNDING
            else "sin explicar (corte, clasificación o definición)",
        }  # fmt: skip

    comparisons = []
    for reference in CCQ_REFERENCES:
        rows = by_year.get(reference["anio"])
        if rows is None:
            continue
        totals = definition_totals(rows, reference["anio"], reference["hasta_mes"])
        comparisons.append({
            **reference,
            "definiciones": {k: compare(usd(v), reference["millones"]) for k, v in totals.items()},
        })  # fmt: skip
    breakdown = {"cantones": [], "sectores": []}
    for (province, canton), values in CCQ_CANTONS.items():
        for year, millions in zip((2024, 2025), values, strict=True):
            if year in by_year:
                totals = definition_totals(
                    by_year[year], year, 9, provincia=province, canton=canton
                )
                breakdown["cantones"].append({"canton": canton, "provincia": province, "anio": year,
                    "ccq_millones": millions,
                    **{k: compare(usd(totals[k]), millions)["diferencia_pct"]
                       for k in ("total_menos_exportaciones", "tarifas_12_15_y_0")}})  # fmt: skip
    for section, values in CCQ_SECTORS.items():
        for year, millions in zip((2024, 2025), values, strict=True):
            if year in by_year:
                totals = definition_totals(by_year[year], year, 9, sector=section)
                breakdown["sectores"].append({"seccion": section, "anio": year,
                    "ccq_millones": millions,
                    **{k: compare(usd(totals[k]), millions)["diferencia_pct"]
                       for k in ("total_menos_exportaciones", "tarifas_12_15_y_0")}})  # fmt: skip
    return {
        "fuentes": ["CCQ Analytics (https://ccq.ec/ccq-analytics/)", CCQ_BULLETIN],
        "definicion_declarada_por_la_ccq": CCQ_DEFINITION,
        "comparaciones": comparisons,
        "desglose_boletin_ene_sep_pct": breakdown,
        "lectura": (
            "Boletín de septiembre de 2025: su definición declarada (tarifas 12/15 % y 0 %, "
            "sin exportaciones) reduce la diferencia de enero–septiembre de 2025 de +2,02 % a "
            "+0,42 %, y en 2021–2023 todas las definiciones difieren entre −0,05 % y −0,13 %. "
            "Visor del 2026-12-25: la resta total − exportaciones se acerca más (+0,08 % en "
            "2024 y +0,57 % en 2025) que la definición del boletín (−1,0 %). Los dos cortes "
            "no siguen la misma definición o el visor incluye la tarifa 5 %; no hay "
            "conciliación exacta."
        ),
        "regla": "Nunca se ajusta una fórmula para forzar coincidencia; la CCQ no se redistribuye.",
    }


def historico_registrar_ventas_sri(
    origen: Annotated[Path, typer.Option(help="Carpeta con los CSV oficiales y manifiesto.json")],
    diccionario: Annotated[Path | None, typer.Option(help="SRI_Diccionario_Ventas.xlsx")] = None,
    revision: Annotated[
        bool, typer.Option(help="Guarda aparte una versión distinta sin reemplazar la vigente")
    ] = False,
) -> None:
    """Copia los CSV oficiales a Bronce y los registra en MANIFEST.csv (URL, fecha, SHA-256).

    No sobrescribe un archivo existente con otro contenido: una nueva publicación del SRI se
    revisa antes de reemplazar la anterior."""
    manifest_path = config.CRUDO / "MANIFEST.csv"
    with manifest_path.open(encoding="utf-8") as stream:
        existing = {r["archivo"]: r for r in csv.DictReader(stream)}
    acquired = {}
    browser_manifest = origen / "manifiesto.json"
    if browser_manifest.is_file():
        acquired = {a["archivo"]: a for a in json.loads(browser_manifest.read_text())["archivos"]}
    files = sorted(origen.glob("sri_ventas_20[0-9][0-9].csv"))
    if diccionario:
        files.append(diccionario)
    added, unchanged = [], []
    for source in files:
        name = "SRI_Diccionario_Ventas.xlsx" if source == diccionario else source.name
        year = name[11:15] if name.startswith("sri_ventas_") else None
        relative = f"sri/ventas/{year}/{name}" if year else f"sri/ventas/{name}"
        digest = sha256_archivo(source)
        info = acquired.get(name, {})
        if info and info["sha256"] != digest:
            raise typer.BadParameter(f"{name}: el SHA-256 no coincide con el de la adquisición")
        previous = existing.get(relative)
        if previous and previous["sha256"] != digest:
            if not revision:
                raise typer.BadParameter(
                    f"{name}: ya existe otra versión en Bronce ({previous['sha256'][:12]}); "
                    "compárela y regístrela con --revision"
                )
            stem, suffix = name.rsplit(".", 1)
            relative = str(Path(relative).parent / "revisiones" / f"{stem}__{digest[:12]}.{suffix}")
            previous = existing.get(relative)
        target = config.CRUDO / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copy2(source, target)
        if previous:
            unchanged.append(relative)
            continue
        url = info.get("url") or DICTIONARY_URL
        note = (
            ("REVISIÓN: no reemplaza la versión vigente; " if "/revisiones/" in relative else "")
            + f"SRI Ventas-Compras; {source.stat().st_size} bytes; licencia {LICENSE}; "
            f"ficha {CATALOG.format(year=year) if year else DATASET_PAGE}; adquirido "
            f"{info.get('adquirido', 'navegador')} con fetch del mismo origen (el servidor no "
            "responde a clientes sin navegador)"
        )
        existing[relative] = {
            "archivo": relative, "url_origen": url,
            "fecha_descarga": (info.get("adquirido") or datetime.now(UTC).isoformat())[:10],
            "fecha_corte": "", "sha256": digest, "descargado_por": "Muzo", "nota": note,
        }  # fmt: skip
        added.append(relative)
    if added:
        with manifest_path.open("a", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(next(iter(existing.values()))))
            for relative in added:
                writer.writerow(existing[relative])
    typer.echo(json.dumps({"registrados": added, "sin_cambios": unchanged}, ensure_ascii=False))


def historico_ventas_sri(
    anios: Annotated[list[int] | None, typer.Option("--anio", help="Años a procesar")] = None,
    destino: Annotated[Path | None, typer.Option(help="Carpeta de salida (Plata)")] = None,
) -> None:
    """Lee, valida y agrega los CSV de Bronce: Plata por año, serie compacta y calidad.

    Escribe en una carpeta temporal y solo reemplaza la salida si todos los años validan; si
    alguno falla, conserva la última lectura válida y deja `diagnostico.json`."""
    import polars as pl

    from etl.fuentes.sri_ventas import (
        MEASURES,
        compact_series,
        equivalent_columns,
        fingerprint,
        read_dictionary,
        read_year,
        to_decimal,
        year_profile,
    )

    target = destino or SILVER
    target.mkdir(parents=True, exist_ok=True)
    dictionary = read_dictionary(BRONZE / "SRI_Diccionario_Ventas.xlsx")
    available = sorted(int(p.name) for p in BRONZE.iterdir() if p.is_dir() and p.name.isdigit())
    years = anios or available
    temp = target.parent / (target.name + ".tmp")
    shutil.rmtree(temp, ignore_errors=True)
    temp.mkdir(parents=True)
    loaded, profiles = [], []
    try:
        for year in years:
            data = read_year(BRONZE / str(year) / f"sri_ventas_{year}.csv", year, dictionary)
            loaded.append(data)
            profiles.append(year_profile(data))
            rows = [r | {m: to_decimal(r[m]) for m in MEASURES} for r in data.rows]
            schema = {m: pl.Decimal(24, 4) for m in MEASURES}
            pl.DataFrame(rows, schema_overrides=schema, infer_schema_length=None).write_parquet(
                temp / f"{year}.parquet"
            )
    except ValueError as error:  # SchemaError hereda de ValueError
        diagnostic = {"fecha": datetime.now(UTC).isoformat(), "anio": year, "error": str(error)}
        (target / "diagnostico.json").write_text(json.dumps(diagnostic, ensure_ascii=False))
        shutil.rmtree(temp, ignore_errors=True)
        typer.echo(json.dumps({"status": "rechazado_se_conserva_la_ultima_lectura", **diagnostic},
                              ensure_ascii=False))  # fmt: skip
        raise typer.Exit(code=1) from error
    index, key_bytes, value_bytes = compact_series(loaded)
    last = max(loaded, key=lambda d: d.year)
    last_month = max(r["mes"] for r in last.rows)
    metadata = {
        "fuente": "Servicio de Rentas Internas (SRI), Datasets, Ventas - Compras",
        "formulario": "104 (declaración del IVA)",
        "url": DATASET_PAGE,
        "fichas_catalogo": {str(d.year): CATALOG.format(year=d.year) for d in loaded},
        "licencia": LICENSE,
        "atribucion": ATTRIBUTION,
        "unidad": "USD corrientes",
        "grano": "año, mes, provincia, cantón y sector CIIU nivel 1 (agregado; sin empresas)",
        "periodo": {"desde": f"{loaded[0].year}-01", "hasta": f"{last.year}-{last_month:02d}"},
        "ediciones_diccionario": sorted({d.edition for d in loaded}),
        "equivalencias": equivalent_columns(dictionary),
        "archivos": {str(d.year): d.sha256 for d in loaded},
        "licencia_por_anio": {str(d.year): CATALOG_LICENSES.get(d.year) for d in loaded},
        "redistribucion_csv": sorted(d.year for d in loaded if CATALOG_LICENSES.get(d.year)),
        "version": (
            "SHA-256 de cada archivo y fecha de adquisición en MANIFEST.csv; la fecha de las "
            "fichas del catálogo no refleja la actualización del contenido (2026 llega a "
            "septiembre aunque su ficha se modificó el 2026-06-05)"
        ),
        "procesado": date.today().isoformat(),
        "limites": (
            "Ventas declaradas en el formulario 104 por mes, provincia, cantón y sector; no "
            "identifican contribuyentes ni separan personas naturales de sociedades. No se "
            "reparten entre empresas ni equivalen a ingresos financieros de la SCVS."
        ),
    }
    series = {**metadata, **index, "huella": fingerprint(index, key_bytes, value_bytes)}
    (temp / "serie_claves.bin").write_bytes(key_bytes)
    (temp / "serie_medidas.bin").write_bytes(value_bytes)
    (temp / "serie.json").write_text(json.dumps(series, ensure_ascii=False, indent=1), "utf-8")
    quality = {
        "generado": datetime.now(UTC).isoformat(),
        "anios": profiles,
        "definicion_ventas_locales": {
            "estado": "provisional",
            "calculo": "TOTAL_VENTAS − EXPORTACIONES",
            "nota": (
                "El diccionario del dataset define TOTAL_VENTAS como «todas las operaciones "
                "gravadas» y no cita casilleros. La guía del formulario del IVA (SRI, 15-06-2026) "
                "define las ventas por tarifa (401–411 distinta de cero, 410–420 variable, "
                "425–435 5 % desde abril de 2024, 403–406 tarifa 0 %), exportaciones (407 bienes, "
                "408 servicios) y el total 419 (fórmula del casillero 563), pero no establece qué "
                "casillero produce cada columna del CSV. El portal muestra por separado los "
                "campos documentados; la resta no se presenta como ventas locales verificadas."
            ),
            "guia_formulario_iva": GUIDE_URL,
        },
        "contraste_externo": external_contrast({d.year: d.rows for d in loaded}),
    }  # fmt: skip
    (temp / "calidad.json").write_text(
        json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for item in temp.iterdir():
        item.replace(target / item.name)
    temp.rmdir()
    (target / "diagnostico.json").unlink(missing_ok=True)
    summary = {"status": "procesado", "anios": years, "filas": series["filas"],
               "huella": series["huella"], "destino": str(target)}  # fmt: skip
    typer.echo(json.dumps(summary, ensure_ascii=False))


def historico_contrastar_ventas_sri(
    referencia: Annotated[Path, typer.Option(help="Carpeta del piloto con resultados/*.csv")],
    destino: Annotated[Path | None, typer.Option(help="JSON de evidencia")] = None,
    api: Annotated[str, typer.Option(help="API local a contrastar")] = "http://127.0.0.1:8001",
) -> None:
    """Contrasta Bronce (SHA-256), Plata (lectura del ETL) y API con el piloto de referencia.

    Solo lectura. Compara por periodo los campos disponibles en cada capa: el API sirve
    importes, no conteos de filas. No impone los totales del piloto a una versión distinta."""
    import urllib.request

    from etl.fuentes.sri_ventas import (
        SCALE,
        TARIFF_FIELDS,
        monthly_controls,
        read_dictionary,
        read_year,
    )

    def rows_of(name):
        with (referencia / "resultados" / name).open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    manifest = {r["sha256"]: r for r in rows_of("manifest.csv")}
    with (config.CRUDO / "MANIFEST.csv").open(encoding="utf-8") as stream:
        bronze = {r["sha256"]: r["archivo"] for r in csv.DictReader(stream)
                  if r["archivo"].startswith("sri/ventas/")}  # fmt: skip
    hashes = {r["archivo"]: {"sha256": h, "bronce": bronze.get(h)} for h, r in manifest.items()}
    reference = {(int(r["anio"]), int(r["mes"])): r for r in rows_of("mensual.csv")}
    years = sorted({y for y, _ in reference})
    dictionary = read_dictionary(BRONZE / "SRI_Diccionario_Ventas.xlsx")
    silver: dict = {}
    for year in years:
        data = read_year(BRONZE / str(year) / f"sri_ventas_{year}.csv", year, dictionary)
        silver |= monthly_controls(data.rows)
    served = {}
    for year in years:
        with urllib.request.urlopen(f"{api}/v1/contexto/ventas-sri?anio={year}") as response:
            for item in json.load(response)["serie"]:
                if item["anio"] == year:
                    served[(year, item["mes"])] = item

    def as_decimal(value: int) -> Decimal:
        return Decimal(value) / SCALE

    differences, compared = [], 0
    for key, expected in sorted(reference.items()):
        ours = silver.get(key)
        api_row = served.get(key, {})
        for field, value in expected.items():
            if field in ("anio", "mes"):
                continue
            target = Decimal(value)
            mine = ours[field] if ours else None
            if mine is not None and field.endswith("_usd"):
                mine = as_decimal(mine)
            compared += 1
            if mine is None or Decimal(mine) != target:
                differences.append({"periodo": key, "campo": field, "capa": "plata",
                                    "referencia": value, "observatorio": str(mine)})  # fmt: skip
        if api_row:
            total, exports = Decimal(api_row["total_ventas"]), Decimal(api_row["exportaciones"])
            tariffs = [Decimal(api_row[f]) for f in TARIFF_FIELDS if api_row.get(f) is not None]
            checks = {
                "total_usd": total, "exportaciones_usd": exports,
                "total_menos_exportaciones_usd": total - exports,
                "gravada_mas_cero_usd": Decimal(api_row["ventas_netas_tarifa_gravada"])
                + Decimal(api_row["ventas_netas_tarifa_0"]),
                "suma_campos_tarifa_usd": sum(tariffs),
            }  # fmt: skip
            for field, value in checks.items():
                compared += 1
                if value != Decimal(expected[field]):
                    item = {"periodo": key, "campo": field, "capa": "api"}
                    differences.append(
                        item | {"referencia": expected[field], "observatorio": str(value)}
                    )
        else:
            differences.append({"periodo": key, "campo": "*", "capa": "api", "referencia": "mes",
                                "observatorio": "ausente"})  # fmt: skip
    report = {
        "fecha": datetime.now(UTC).isoformat(),
        "alcance": f"{len(reference)} meses ({years[0]}-01 a {max(reference)[0]}-"
        f"{max(reference)[1]:02d}); no se extrapola a otros años",
        "bronce_sha256": hashes,
        "comparaciones": compared,
        "diferencias": differences,
        "resultado": "coincide" if not differences else "hay diferencias",
        "capas": {
            "bronce": "SHA-256 de los archivos contra resultados/manifest.csv",
            "plata": "conteos e importes por mes desde la lectura validada del ETL",
            "api": "importes mensuales servidos por /v1/contexto/ventas-sri (sin conteos)",
        },
    }
    text = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    if destino:
        destino.write_text(text + "\n", encoding="utf-8")
    typer.echo(text)
    if differences:
        raise typer.Exit(code=1)


def register(app: typer.Typer) -> None:
    app.command("registrar-ventas-sri")(historico_registrar_ventas_sri)
    app.command("ventas-sri")(historico_ventas_sri)
    app.command("contrastar-ventas-sri")(historico_contrastar_ventas_sri)
