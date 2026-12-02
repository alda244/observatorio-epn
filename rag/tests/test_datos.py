"""Consultas de datos: conteos (CU-08) y series (CU-09).

La interpretación de la pregunta se prueba sola; el motor, con un cliente de B
falso que tiene cifras por ejercicio, para no depender de la API en la CI.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from rag.cliente_b import ClienteBArchivo
from rag.config import RAIZ_REPO, Config
from rag.motor import SIN_DATO, Motor
from rag.motor.datos import es_conteo, es_serie, interpretar_conteo, interpretar_serie, lugar
from rag.pipeline import ingerir

DATOS = Path(__file__).parent / "datos"
CIIU = RAIZ_REPO / "etl/datos/crudo/2025/bi_ciiu.csv"


@pytest.mark.parametrize("pregunta, filtros", [
    ("¿Cuántas tecnológicas grandes hay en Pichincha?", {"grupo": "TEC", "tamano": "grande", "provincia": "PICHINCHA"}),
    ("¿Cuántas empresas hay en el Observatorio?", {}),
    ("Número de empresas de comercio medianas en Santo Domingo",
     {"grupo": "G", "tamano": "mediana", "provincia": "SANTO DOMINGO DE LOS TSACHILAS"}),
    ("¿Cuántas manufactureras hay en Cañar?", {"grupo": "C", "provincia": "CAÑAR"}),
    ("¿Cuántas empresas financieras hay en Los Ríos?", {"grupo": "K", "provincia": "LOS RIOS"}),
    ("¿Cuántas empresas pequeñas de software hay en El Oro?",
     {"grupo": "TEC", "tamano": "micro_pequena", "provincia": "EL ORO"}),
])
def test_interpretar_conteo(pregunta, filtros):
    assert es_conteo(pregunta)
    assert interpretar_conteo(pregunta)[0] == filtros


@pytest.mark.parametrize("pregunta", [
    "¿Cuántos empleados tiene Pronaca?",
    "¿Cuánto vendió Tiendas Tuti en 2025?",
    "¿Qué empresas desarrollan software en Cuenca?",
])
def test_no_es_conteo(pregunta):
    assert not es_conteo(pregunta)


def test_interpretar_serie():
    anios = list(range(2012, 2026))
    assert interpretar_serie("¿Cómo cambiaron las ventas de Telconet entre 2015 y 2025?", anios) == (
        "ventas", "Ventas", True, list(range(2015, 2026)))
    campo, _, monetaria, pedidos = interpretar_serie("Evolución de los empleados de Tuti desde 2020", anios)
    assert (campo, monetaria, pedidos) == ("empleados", False, list(range(2020, 2026)))
    assert interpretar_serie("Tendencia de la utilidad de Pronaca", anios)[3] == anios
    assert es_serie("¿Cómo ha crecido Datafast?") and not es_serie("¿Qué hace Datafast?")


def test_lugar():
    assert lugar("SANTO DOMINGO DE LOS TSACHILAS") == "Santo Domingo de los Tsachilas"
    assert lugar("EL ORO") == "El Oro"


def _cifra(anio: int, ventas: float | None, empleados: int = 100, alerta: bool = False) -> dict:
    return {"anio": anio, "ventas": ventas, "empleados": empleados, "tiene_alerta": alerta,
            "procedencia": {"fuente_url": f"https://scvs/ranking_{anio}.xlsx", "fecha_corte": "2026-10-22"}}


class ClienteBFalso(ClienteBArchivo):
    """Cliente de archivo con lo que solo la API tiene: conteos y cifras por ejercicio."""

    def __init__(self, *a, **kw) -> None:
        super().__init__(*a, **kw)
        self.pedidos: list[dict] = []

    def url_listado(self, **filtros) -> str:
        return "http://api-b/v1/empresas?" + "&".join(f"{k}={v}" for k, v in filtros.items())

    def contar(self, **filtros) -> int:
        self.pedidos.append(filtros)
        return 45 if filtros else 14029

    def procedencia_universo(self) -> dict:
        return {"fuente_url": "https://scvs/ranking_2025.xlsx", "fecha_corte": "2026-10-22", "anio": 2025}

    def empresa(self, expediente: str) -> dict | None:
        e = super().empresa(expediente)
        if e and expediente == "72951":  # 2013 falta en el ranking
            e = {**e, "cifras": [_cifra(2012, 66.0), _cifra(2014, 135.0), _cifra(2015, 124.6, alerta=True),
                                 _cifra(2016, None)]}
        return e


@pytest.fixture
def motor(tmp_path: Path) -> Motor:
    cfg = Config(
        fuente_empresas=DATOS / "empresas.csv", fichas=tmp_path / "sin.csv", fuente_b="archivo",
        catalogo_ciiu=CIIU, documentos=tmp_path / "documentos", indice=tmp_path / "indice",
        trazas=tmp_path / "trazas.jsonl", modelo_embeddings="hash-512",
        umbral_similitud=0.05, umbral_fuerte=0.95,
    )
    ingerir(cfg, reconstruir=True)
    return Motor(cfg, cliente_b=ClienteBFalso(cfg.fuente_empresas))


def test_conteo_con_universo_y_dos_citas(motor):
    r = motor.responder("¿Cuántas tecnológicas grandes hay en Pichincha?")
    assert r.modo == "datos"
    assert motor.cliente_b.pedidos[0] == {"grupo": "TEC", "tamano": "grande", "provincia": "PICHINCHA"}
    assert r.respuesta.startswith("Hay 45 empresas tecnológicas grandes con sede en la provincia de Pichincha")
    assert "14.029" in r.respuesta and "no es el total de empresas del país" in r.respuesta
    assert [c["fuente_tipo"] for c in r.citas] == ["api_observatorio", "scvs_ranking"]
    assert r.advertencias == ["El tamaño de cada empresa es el del ejercicio 2025."]


def test_conteo_por_ciudad_orienta_a_la_provincia(motor):
    r = motor.responder("¿Cuántas tecnológicas hay en Guayaquil?")
    assert r.modo == "rechazo" and r.respuesta != SIN_DATO
    assert "por provincia, no por ciudad" in r.respuesta and "Guayas" in r.respuesta
    assert motor.cliente_b.pedidos == []


def test_conteo_sin_api_se_rechaza(motor):
    motor.cliente_b = ClienteBArchivo(DATOS / "empresas.csv")
    r = motor.responder("¿Cuántas tecnológicas grandes hay en Pichincha?")
    assert r.modo == "rechazo" and "requieren la API de B" in r.advertencias[0]


def test_serie_una_cita_por_ejercicio(motor):
    r = motor.responder("¿Cómo cambiaron las ventas de Telconet entre 2012 y 2016?")
    assert r.modo == "datos" and r.consulta["anios"] == [2012, 2014, 2015, 2016]
    assert "- 2016: sin cifra publicada [4]" in r.respuesta
    assert "Sin cifra publicada en el ranking: 2013." in r.respuesta
    assert "Variación 2012–2015: +88,8 %" in r.respuesta  # la variación usa el último año con cifra
    assert [c["fuente_url"] for c in r.citas][0] == "https://scvs/ranking_2012.xlsx"
    assert all(re.search(rf"\[{c['n']}\]", r.respuesta) for c in r.citas)


def test_serie_de_empleados_advierte_y_avisa_anios_fuera(motor):
    r = motor.responder("Evolución de los empleados de Telconet entre 2010 y 2015")
    assert "No hay cifras de 2010" in r.advertencias[0]
    assert "inconsistente en 2015" in r.advertencias[1]


def test_serie_sin_api_se_rechaza(motor):
    r = motor.responder("¿Cómo cambiaron las ventas de Otecel entre 2015 y 2025?")
    assert r.modo == "rechazo" and "requieren la API de B" in r.advertencias[0]
