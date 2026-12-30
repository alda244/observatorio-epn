"""Reglas de limpieza, calidad y esquema del ranking empresarial SCVS.

Dos cosas que aparecieron al correr los 16 años y que esta capa resuelve:

- **Columnas que un año no se reportaron.** En el ranking 2014, 51.008 de
  52.210 filas traen `ingreso_total` y `utilidad_neta` en cero: la SCVS no
  publicó esas columnas ese año. Eso no es un dato sucio, es un dato ausente,
  y se marca como tal en vez de descartar la fila.
- **Filas que no cuadran.** Cifras negativas donde no pueden serlo, o ventas
  mayores que el ingreso total habiéndose reportado el ingreso. Esas filas no
  entran a plata, pero tampoco se pierden: se separan con el motivo, que es
  lo que permite rendir cuentas de cada fila del archivo original.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pandera.pandas as pa

UMBRAL_MEDIANA = 1_000_000
UMBRAL_GRANDE = 5_000_000
EMPLEADOS_IMPOSIBLE = 100_000
EMPLEADOS_MINIMO_GRANDE = 10
VECES_MEDIANA_DIVISION = 20

COLUMNAS_CRUDAS = [
    "posicion",
    "anio",
    "posicion_anterior",
    "anio_anterior",
    "expediente",
    "nombre",
    "tipo_compania",
    "actividad",
    "region",
    "provincia",
    "ciudad",
    "tamano_scvs",
    "sector_scvs",
    "empleados",
    "activo",
    "patrimonio",
    "ventas",
    "utilidad_antes_impuesto",
    "utilidad_ejercicio",
    "utilidad_neta",
    "ir_causado",
    "ingreso_total",
]
TEXTO = ["nombre", "tipo_compania", "actividad", "region", "provincia", "ciudad", "sector_scvs"]
CIFRAS = ["empleados", "activo", "patrimonio", "ventas", "utilidad_neta", "ingreso_total"]
# El patrimonio y la utilidad sí pueden ser negativos; estas no.
NO_NEGATIVAS = ["empleados", "activo", "ventas", "ingreso_total"]

ESQUEMA = pa.DataFrameSchema(
    {
        "expediente": pa.Column(int, pa.Check.gt(0), unique=True),
        "anio": pa.Column(int),
        "nombre": pa.Column(str, pa.Check.str_length(min_value=1)),
        "ciiu": pa.Column(str, pa.Check.str_matches(r"^[A-U]\d{4}")),
        "seccion_ciiu": pa.Column(str, pa.Check.isin(list("ABCDEFGHIJKLMNOPQRSTU"))),
        "region": pa.Column(str, pa.Check.isin(["COSTA", "SIERRA", "ORIENTE", "GALAPAGOS"])),
        "provincia": pa.Column(str, nullable=False),
        "empleados": pa.Column(int, pa.Check.ge(0)),
        "activo": pa.Column(float, pa.Check.ge(0)),
        "ventas": pa.Column(float, pa.Check.ge(0)),
        "ingreso_total": pa.Column(float, pa.Check.ge(0)),
        "tamano_derivado": pa.Column(str, pa.Check.isin(["micro_pequena", "mediana", "grande"])),
        "ruc": pa.Column(str, pa.Check.str_matches(r"^\d{13}$"), nullable=True),
    },
    checks=pa.Check(
        # Solo se exige donde el ingreso total se reportó: ver el caso de 2014.
        lambda t: (t["ingreso_total"] <= 0) | (t["ingreso_total"] + 1 >= t["ventas"]),
        error="ventas mayores que el ingreso total reportado",
    ),
    strict=False,
)


def separar_ciiu(df: pd.DataFrame) -> pd.DataFrame:
    partes = df["actividad"].str.split(" - ", n=1)
    df["ciiu"] = partes.str[0].str.strip()
    df["ciiu_descripcion"] = partes.str[1].str.strip()
    df["seccion_ciiu"] = df["ciiu"].str[0]
    df["division_ciiu"] = df["ciiu"].str[:3]
    return df.drop(columns=["actividad", "tamano_scvs"])  # tamano_scvs viene vacía


def quitar_duplicados(df: pd.DataFrame) -> tuple[pd.DataFrame, int, list[int]]:
    """Quita filas idénticas y, si un expediente se repite con filas distintas,
    conserva la de mejor posición y registra cuáles fueron."""
    identicas = int(df.duplicated().sum())
    df = df.drop_duplicates()
    conflicto = sorted(
        df.loc[df["expediente"].duplicated(keep=False), "expediente"].unique().tolist()
    )
    df = df.sort_values(["expediente", "posicion"]).drop_duplicates("expediente", keep="first")
    return df, identicas, conflicto


def marcar_calidad(df: pd.DataFrame) -> pd.DataFrame:
    # "anio" aquí es la columna "Año" del ranking: el ejercicio al que
    # corresponde la "Posición" de esa misma fila, no el ejercicio fiscal de
    # la empresa. En cero significa que la SCVS no le asignó una posición ese
    # ciclo (29 de 30 casos en 2025 sí tienen cifras 2025 completas); no
    # significa que falte el ejercicio. No se usa para excluir del universo.
    df["sin_posicion_ranking"] = df["anio"] == 0
    df["nueva_en_ranking"] = df["anio_anterior"] == 0
    df["sin_ventas"] = df["ventas"] == 0
    df["sin_actividad"] = (df["ventas"] == 0) & (df["activo"] == 0) & (df["ingreso_total"] == 0)
    df["patrimonio_negativo"] = df["patrimonio"] < 0
    df["revisar_utilidad"] = (df["utilidad_neta"] > df["ingreso_total"]) & (df["utilidad_neta"] > 0)
    return df


def marcar_no_reportado(df: pd.DataFrame) -> pd.DataFrame:
    """Distingue «no reportado» de «cero» en las cifras que vienen vacías.

    Una empresa con ventas pero con ingreso total en cero no ingresó cero: ese
    año la SCVS no publicó la columna. Sin esta marca, cualquier promedio o
    razón financiera que use `ingreso_total` de 2014 saldría mal.
    """
    df["ingreso_total_no_reportado"] = (df["ingreso_total"] == 0) & (df["ventas"] > 0)
    df["utilidad_no_reportada"] = (df["utilidad_neta"] == 0) & (df["ventas"] > 0)
    return df


def separar_descartes(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aparta las filas que no pueden entrar a plata, con el motivo.

    Es la cuarentena del pipeline: la fila no se corrige a mano ni se borra en
    silencio, se guarda aparte para poder explicarla.
    """
    negativa = pd.concat([df[c] < 0 for c in NO_NEGATIVAS], axis=1).any(axis=1)
    incoherente = (df["ingreso_total"] > 0) & (df["ventas"] > df["ingreso_total"] + 1)
    motivo = np.select(
        [negativa, incoherente], ["cifra_negativa", "ventas_mayores_que_ingreso"], default=""
    )
    descartes = df.assign(motivo_descarte=motivo)
    return descartes[motivo == ""].copy(), descartes[motivo != ""].copy()


def derivar_tamano(df: pd.DataFrame) -> pd.DataFrame:
    df["tamano_derivado"] = np.select(
        [df["ventas"] > UMBRAL_GRANDE, df["ventas"] > UMBRAL_MEDIANA],
        ["grande", "mediana"],
        default="micro_pequena",
    )
    return df


def alertar_empleados(df: pd.DataFrame) -> pd.DataFrame:
    """Marca el dato de empleados cuando no es creíble, indicando la causa.

    El valor no se corrige: no hay fuente para el número real. El caso que
    originó la regla es Tiendas Tuti (8 empleados y más de USD 1.000 millones).
    """
    df["ventas_por_empleado"] = df["ventas"] / df["empleados"].replace(0, np.nan)
    mediana = (
        df[df["empleados"] >= EMPLEADOS_MINIMO_GRANDE]
        .groupby("division_ciiu")["ventas_por_empleado"]
        .median()
    )
    df["veces_mediana_division"] = df["ventas_por_empleado"] / df["division_ciiu"].map(mediana)
    df["alerta_empleados"] = np.select(
        [
            df["empleados"] > EMPLEADOS_IMPOSIBLE,
            (df["tamano_derivado"] == "grande") & (df["empleados"] < EMPLEADOS_MINIMO_GRANDE),
            df["veces_mediana_division"] > VECES_MEDIANA_DIVISION,
        ],
        ["imposible", "grande_menos_10", "fuera_de_rango_division"],
        default="",
    )
    return df
