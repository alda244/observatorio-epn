"""Panel de calidad: tablero consolidado por `etl historico publicar-calidad` más el estado vivo
de los perfiles y de la vigilancia. Cobertura y evidencia automática no son precisión."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from sqlalchemy import text

from api.config import quality_board, source_watch_report
from api.db import read_only_connection


@lru_cache(maxsize=2)
def _board(path: str, stamp: int) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def quality_dashboard() -> dict | None:
    path = quality_board()
    if not path.is_file():
        return None
    board = _board(str(path), path.stat().st_mtime_ns)
    with read_only_connection(timeout="15s") as connection:
        profiles = (
            connection.execute(
                text("""
                SELECT count(*) FILTER (WHERE estado_descubrimiento = 'verificado') AS verificados,
                       count(*) AS cohorte,
                       count(*) FILTER (WHERE nivel_identidad = 'identidad_juridica_confirmada')
                           AS identidad_confirmada,
                       count(*) FILTER (WHERE nivel_identidad = 'marca_comercial')
                           AS identidad_por_marca,
                       count(*) FILTER (WHERE nivel_identidad = 'evidencia_insuficiente')
                           AS identidad_no_confirmada,
                       count(*) FILTER (WHERE estado_descubrimiento = 'verificado'
                                          AND estado_verificacion = 'completo') AS completos
                FROM public.perfil_empresa""")
            )
            .mappings()
            .one()
        )
        discovery = dict(
            connection.execute(
                text("""SELECT estado_descubrimiento, count(*) FROM public.perfil_empresa
                        GROUP BY 1""")
            ).all()
        )
    watch_file = source_watch_report()
    watch = json.loads(watch_file.read_text(encoding="utf-8")) if watch_file.is_file() else None
    return board | {
        "perfiles_en_vivo": dict(profiles) | {"estados_de_descubrimiento": discovery},
        "vigilancia": watch
        and {
            k: watch.get(k) for k in ("fecha", "criticas", "frescura", "alertas", "conteo_cambios")
        },
    }
