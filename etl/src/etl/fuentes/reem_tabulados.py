"""Cuadros tabulados del INEC REEM (pre-agregados oficiales) -> Plata.

Son 93 tablas ya publicadas por el INEC (`tabulados/csv/Tabulados_REEM_2025/
<cuadro>.csv`), cada una con el mismo patron de 4 bloques: titulo "CUADRO N°
X", descripcion (una celda citada que ocupa varias lineas), un marcador
"Indice", encabezado, filas de dato y notas finales ("*", "**", "Fuente:").
Se usan como contexto agregado para comparar contra los microdatos ya
procesados en `reem.py`, nunca para reemplazarlos ni para cruzar con SCVS.

Formato numerico de esta fuente (distinto del de los microdatos REEM): punto
de millar, coma decimal, y "%" opcional -- nunca punto decimal.
"""

from __future__ import annotations

import csv
import re

import polars as pl

from etl.common import guardar_json, log
from etl.pipeline.historical.shared import CRUDO_INEC, PLATA_HISTORICO, write_parquet

DESTINO = PLATA_HISTORICO / "inec" / "reem_tabulados"
CARPETA = CRUDO_INEC / "reem" / "tabulados" / "csv" / "Tabulados_REEM_2025"
NUMERO_RE = re.compile(r"^-?[\d.]+(,\d+)?%?$")


def _read_rows(path) -> list[list[str]]:
    with open(path, encoding="latin-1", newline="") as f:
        filas = list(csv.reader(f, delimiter="\t"))
    return [f for f in filas if any(c.strip() for c in f)]


def _parse_valor(token: str) -> tuple[float | None, bool]:
    token = token.strip()
    if not token or not NUMERO_RE.match(token):
        return None, False
    es_porcentaje = token.endswith("%")
    limpio = token.removesuffix("%").replace(".", "").replace(",", ".")
    try:
        return float(limpio), es_porcentaje
    except ValueError:
        return None, False


def tidy_cuadro(filas: list[list[str]], cuadro: str) -> tuple[list[dict], dict]:
    """Vuelve largo un cuadro; devuelve registros y metadatos (titulo, omitido)."""
    if len(filas) < 4:
        return [], {"titulo": None, "omitido": "estructura_no_reconocida"}
    titulo = filas[1][0].replace("\n", " ").strip() if filas[1] else None
    header = [c.strip() for c in filas[3]]
    header = header[: max(i for i, c in enumerate(header) if c) + 1] if any(header) else []
    if len(header) < 2:
        return [], {"titulo": titulo, "omitido": "encabezado_no_reconocido"}

    registros = []
    for fila in filas[4:]:
        categoria = fila[0].strip() if fila else ""
        valores_resto = [c for c in fila[1 : len(header)] if c.strip()]
        if not categoria or not valores_resto:
            continue  # nota al pie o fuente: solo la primera celda tiene texto
        for columna, token in zip(header[1:], fila[1 : len(header)], strict=False):
            valor, es_porcentaje = _parse_valor(token)
            registros.append(
                {
                    "cuadro": cuadro,
                    "categoria": categoria,
                    "serie": columna,
                    "valor": valor,
                    "valor_crudo": token.strip(),
                    "es_porcentaje": es_porcentaje,
                }
            )
    return registros, {"titulo": titulo, "omitido": None}


def read_indice() -> pl.DataFrame:
    filas = _read_rows(CARPETA / "Índice.csv")
    registros = [
        {"cuadro": f[0].strip(), "contenido": f[1].strip()}
        for f in filas
        if len(f) > 1 and f[0].strip() and f[1].strip() and f[0].strip() != "Cuadro N°"
    ]
    return pl.DataFrame(registros)


def run() -> dict:
    todos_los_registros = []
    metadatos = {}
    for path in sorted(CARPETA.glob("*.csv")):
        if path.name == "Índice.csv":
            continue
        cuadro = path.stem
        registros, meta = tidy_cuadro(_read_rows(path), cuadro)
        metadatos[cuadro] = {**meta, "filas": len(registros)}
        todos_los_registros.extend(registros)
        if meta["omitido"]:
            log.warning("reem_tabulados %s omitido: %s", cuadro, meta["omitido"])

    frame = pl.DataFrame(todos_los_registros) if todos_los_registros else pl.DataFrame()
    if frame.height:
        write_parquet(frame, DESTINO / "cuadros.parquet", {"fuente": "INEC REEM tabulados 2025"})
    indice = read_indice()
    write_parquet(indice, DESTINO / "indice.parquet", {"fuente": "INEC REEM tabulados 2025"})

    resumen = {
        "cuadros_procesados": sum(1 for m in metadatos.values() if not m["omitido"]),
        "cuadros_omitidos": {k: v["omitido"] for k, v in metadatos.items() if v["omitido"]},
        "filas_totales": frame.height,
        "cuadros_en_indice": indice.height,
        "detalle": metadatos,
    }
    guardar_json(DESTINO / "resumen.json", resumen)
    log.info(
        "reem_tabulados: %s cuadros, %s filas, %s omitidos",
        len(metadatos),
        frame.height,
        len(resumen["cuadros_omitidos"]),
    )
    return resumen


if __name__ == "__main__":
    run()
