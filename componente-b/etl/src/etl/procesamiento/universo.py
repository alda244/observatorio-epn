"""Reproduce el universo original y el piloto a partir del ranking SCVS de 2025."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from etl import config
from etl.common import guardar_json, sha256_archivo
from etl.fuentes.ranking_schema import UMBRAL_GRANDE, UMBRAL_MEDIANA
from etl.procesamiento.selection import BASELINE_FILE

TOP_N = 50
GRUPOS = ("TEC", *config.SECCIONES)
URL_FUENTE = "https://appscvsmovil.supercias.gob.ec/ranking/recursos/archivos/ranking_2025.xlsx"

RENOMBRE = {
    "Expediente": "expediente",
    "Nombre": "nombre",
    "Tipo Compañia": "tipo_compania",
    "Región": "region",
    "Provincia": "provincia",
    "Ciudad": "ciudad",
    "Sector": "sector_scvs",
    "Cant. Empleados": "empleados",
    "Activio\n2025": "activo",
    "Patrimonio\n2025": "patrimonio",
    "Ingreso por ventas\n2025": "ventas",
    "Utilidad neta\n2025": "utilidad_neta",
    "Ingreso Total\n2025": "ingreso_total",
}


def grupo_de(ciiu: str) -> str | None:
    """Devuelve el grupo del universo para un código CIIU, o None si no entra."""
    if ciiu.startswith(config.PREFIJOS_TEC):
        return "TEC"
    if ciiu[:1] in config.SECCIONES:
        return ciiu[:1]
    return None


def tamano_de(ventas: float) -> str:
    """Tamaño derivado por ventas anuales (COPCI)."""
    if ventas > UMBRAL_GRANDE:
        return "grande"
    if ventas > UMBRAL_MEDIANA:
        return "mediana"
    return "micro_pequena"


def leer_ranking(ruta: Path) -> tuple[pd.DataFrame, str]:
    """Lee el ranking crudo (encabezado en la segunda fila) y la fecha de corte."""
    corte = str(pd.read_excel(ruta, engine="calamine", header=None, nrows=1).iloc[0, 0])
    df = pd.read_excel(ruta, engine="calamine", header=1)
    return df, corte.replace("Fecha de corte - ", "").strip()


def preparar(df: pd.DataFrame) -> pd.DataFrame:
    actividad = df["Actividad económica"].astype(str)
    out = df.rename(columns=RENOMBRE)[list(RENOMBRE.values())].copy()
    out["anio"] = df["Año"]
    out["ciiu"] = actividad.str.split(" - ", n=1).str[0].str.strip()
    out["ciiu_descripcion"] = actividad.str.split(" - ", n=1).str[1].str.strip()
    out["seccion_ciiu"] = out["ciiu"].str[:1]
    out["division_ciiu"] = out["ciiu"].str[:3]
    for col in ("nombre", "provincia", "ciudad", "region", "tipo_compania"):
        out[col] = out[col].astype(str).str.strip()
    out["grupo"] = out["ciiu"].map(grupo_de)
    out["tamano_derivado"] = out["ventas"].map(tamano_de)
    # Sociedades de cartera: CIIU K642 o "HOLDING" en la razón social.
    out["es_holding"] = out["ciiu"].str.startswith("K642") | out["nombre"].str.upper().str.contains(
        "HOLDING", regex=False
    )
    # Alerta del caso señalado por el director (Tiendas Tuti: 8 empleados y
    # más de USD 1.000 millones en ventas): grande por ventas con < 10 empleados.
    out["alerta_empleados"] = (out["tamano_derivado"] == "grande") & (out["empleados"] < 10)
    return out


def generar() -> dict:
    # La serie histórica reorganizó los rankings. Para reproducir el piloto,
    # se prefiere el corte original si existen ambos archivos.
    archivo = config.DATOS / "crudo/2025/ranking_2025.xlsx"
    if not archivo.is_file():
        archivo = config.DATOS / "crudo/scvs/rankings/2025/ranking_2025.xlsx"
    salida = (config.DATOS / BASELINE_FILE).parent
    crudo, corte = leer_ranking(archivo)
    salida.mkdir(parents=True, exist_ok=True)
    filas_crudo = len(crudo)
    df = preparar(crudo)

    duplicados = int(df.duplicated("expediente").sum())
    df = df.drop_duplicates("expediente", keep="first")
    anio_cero = int((df["anio"] == 0).sum())

    en_grupo = df[df["grupo"].notna()]
    universo = en_grupo[
        (en_grupo["grupo"] == "TEC") | (en_grupo["tamano_derivado"] != "micro_pequena")
    ].copy()
    universo = universo.sort_values(["grupo", "ventas"], ascending=[True, False])
    universo["rank_grupo"] = (
        universo.groupby("grupo")["ventas"].rank(ascending=False, method="first").astype(int)
    )

    columnas = [
        "expediente",
        "nombre",
        "grupo",
        "ciiu",
        "ciiu_descripcion",
        "seccion_ciiu",
        "division_ciiu",
        "tamano_derivado",
        "tipo_compania",
        "region",
        "provincia",
        "ciudad",
        "empleados",
        "activo",
        "patrimonio",
        "ventas",
        "utilidad_neta",
        "ingreso_total",
        "es_holding",
        "alerta_empleados",
        "rank_grupo",
    ]
    universo[columnas].to_csv(salida / "universo_2025.csv", index=False, encoding="utf-8")

    # Listas top 50 por grupo.
    tops: dict[str, pd.DataFrame] = {}
    for g in GRUPOS:
        cand = universo[universo["grupo"] == g]
        if g == "K":
            cand = cand[~cand["es_holding"]]
        top = cand.nlargest(TOP_N, "ventas").copy()
        top.insert(0, "posicion", range(1, len(top) + 1))
        tops[g] = top
        top[["posicion", *columnas]].to_csv(
            salida / f"top50_{g.lower()}.csv", index=False, encoding="utf-8"
        )

    # Piloto: 300 tecnológicas medianas y grandes + top 50 de G, C, M, K.
    tec = universo[
        (universo["grupo"] == "TEC") & (universo["tamano_derivado"] != "micro_pequena")
    ].copy()
    tec["criterio_piloto"] = "tecnologica_mediana_grande"
    partes = [tec]
    for g in config.SECCIONES:
        t = tops[g].drop(columns="posicion").copy()
        t["criterio_piloto"] = f"top50_{g.lower()}"
        partes.append(t)
    piloto = pd.concat(partes, ignore_index=True)
    piloto["en_top50_tec"] = piloto["expediente"].isin(tops["TEC"]["expediente"])
    piloto[[*columnas, "criterio_piloto", "en_top50_tec"]].to_csv(
        salida / "piloto_500.csv", index=False, encoding="utf-8"
    )

    conteo = (
        en_grupo.groupby(["grupo", "tamano_derivado"]).size().unstack(fill_value=0).to_dict("index")
    )
    calidad = {
        "fuente_url": URL_FUENTE,
        "archivo": archivo.relative_to(config.DATOS).as_posix(),
        "sha256": sha256_archivo(archivo),
        "fecha_corte": corte,
        "filas_crudo": filas_crudo,
        "expedientes_duplicados_eliminados": duplicados,
        "filas_con_anio_cero": anio_cero,
        "filas_con_ventas_cero": int((df["ventas"] == 0).sum()),
        "columna_tamano_vacia": bool(crudo["Tamaño"].isna().all()),
        "grandes_con_menos_de_10_empleados": int(df["alerta_empleados"].sum()),
        "grandes_total": int((df["tamano_derivado"] == "grande").sum()),
        "empleados_maximo_declarado": int(df["empleados"].max()),
        "conteo_por_grupo_y_tamano": conteo,
        "universo_por_grupo": universo["grupo"].value_counts().to_dict(),
        "universo_total": len(universo),
        "holdings_en_universo": int(universo["es_holding"].sum()),
        "piloto_total": len(piloto),
        "piloto_por_criterio": piloto["criterio_piloto"].value_counts().to_dict(),
        "piloto_con_alerta_empleados": int(piloto["alerta_empleados"].sum()),
    }
    guardar_json(salida / "calidad_2025.json", calidad)
    return calidad
