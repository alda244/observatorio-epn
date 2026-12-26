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
# Contraste externo informado por el usuario (visor Power BI de CCQ Analytics); no se pudo leer
# de forma independiente porque la página carga el tablero con JavaScript.
EXTERNAL = {
    "fuente": "CCQ Analytics, «Ventas locales en el Ecuador» (https://ccq.ec/ccq-analytics/)",
    "valores": [{"anio": 2025, "periodo": "enero–diciembre", "usd": "227208000000",
                 "precision": "millones de USD redondeados",
                 "origen": "cifra del visor informada por el usuario el 25-12-2026"}],
}  # fmt: skip


def historico_registrar_ventas_sri(
    origen: Annotated[Path, typer.Option(help="Carpeta con los CSV oficiales y manifiesto.json")],
    diccionario: Annotated[Path | None, typer.Option(help="SRI_Diccionario_Ventas.xlsx")] = None,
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
            raise typer.BadParameter(
                f"{name}: ya existe otra versión en Bronce ({previous['sha256'][:12]}); revísela"
            )
        target = config.CRUDO / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copy2(source, target)
        if previous:
            unchanged.append(relative)
            continue
        url = info.get("url") or DICTIONARY_URL
        note = (
            f"SRI Ventas-Compras; {source.stat().st_size} bytes; licencia {LICENSE}; "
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
    contrast = []
    for reference in EXTERNAL["valores"]:
        profile = next((p for p in profiles if p["anio"] == reference["anio"]), None)
        if not profile or profile["meses_ausentes"]:
            continue
        ours = Decimal(profile["provisional_total_menos_exportaciones_usd"])
        external = Decimal(reference["usd"])
        computed = profile["provisional_total_menos_exportaciones_usd"]
        contrast.append({
            **reference,
            "observatorio_total_menos_exportaciones_usd": computed,
            "diferencia_usd": str(ours - external),
            "diferencia_pct": str(((ours - external) / external * 100).quantize(Decimal("0.001"))),
            "estado": "diferencia sin explicar; no se ajusta ni se da por validada",
        })  # fmt: skip
    quality = {
        "generado": datetime.now(UTC).isoformat(),
        "anios": profiles,
        "definicion_ventas_locales": {
            "estado": "provisional",
            "calculo": "TOTAL_VENTAS − EXPORTACIONES",
            "nota": (
                "El diccionario define TOTAL_VENTAS como «todas las operaciones gravadas» sin "
                "precisar si incluye exportaciones; la aditividad de tarifa variable y 5 % cambia "
                "entre años (ver identidades). El portal muestra por separado los campos "
                "documentados (total declarado y exportaciones)."
            ),
        },
        "contraste_externo": {"fuente": EXTERNAL["fuente"], "comparaciones": contrast,
                              "pendiente": "Boletín de ventas de septiembre de 2025 (lista "
                              "cargada con JavaScript; no se obtuvo el PDF)."},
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


def register(app: typer.Typer) -> None:
    app.command("registrar-ventas-sri")(historico_registrar_ventas_sri)
    app.command("ventas-sri")(historico_ventas_sri)
