"""Pruebas de la API ``/chat`` y de la demostración portátil, sin red ni modelos."""

from __future__ import annotations

import base64
import io
import json
import re
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from rag.config import RAIZ_REPO, Config  # noqa: E402
from rag.demo import cuaderno, pagina_grabada  # noqa: E402
from rag.motor import SIN_DATO  # noqa: E402
from rag.pipeline import ingerir  # noqa: E402
from rag.servidor import crear_app  # noqa: E402

DATOS = Path(__file__).parent / "datos"


@pytest.fixture
def cfg(tmp_path: Path) -> Config:
    fichas = tmp_path / "fichas.csv"
    fichas.write_text("expediente\n", encoding="utf-8")
    c = Config(
        fuente_empresas=DATOS / "empresas.csv", fichas=fichas, documentos=tmp_path / "docs",
        catalogo_ciiu=RAIZ_REPO / "etl/datos/crudo/2025/bi_ciiu.csv",
        indice=tmp_path / "indice", trazas=tmp_path / "trazas.jsonl",
        modelo_embeddings="hash-512", umbral_similitud=0.05, umbral_fuerte=0.95,
    ).sin_llm()
    ingerir(c)
    return c


@pytest.fixture
def cliente(cfg: Config):
    with TestClient(crear_app(cfg)) as c:
        yield c


def test_chat_responde_con_los_campos_del_contrato(cliente):
    d = cliente.post("/chat", json={"pregunta": "¿Qué hace Telconet?"}).json()
    assert set(d) == {"traza_id", "respuesta", "modo", "citas", "cifras", "advertencias", "latencia_ms"}
    assert d["modo"] == "extractivo"
    assert {"n", "titulo", "fuente_url", "fecha"} <= set(d["citas"][0])
    assert "frag_id" not in d["citas"][0]


def test_chat_rechaza_lo_que_no_tiene_respaldo(cliente):
    d = cliente.post("/chat", json={"pregunta": "xyzzy qwfp"}).json()
    assert (d["modo"], d["respuesta"], d["citas"]) == ("rechazo", SIN_DATO, [])


@pytest.mark.parametrize("cuerpo", [
    {}, {"pregunta": "a"}, {"pregunta": "    "}, {"pregunta": "a" * 501},
    {"pregunta": "software", "filtros": {"sector": "TEC"}},
])
def test_chat_pregunta_invalida(cliente, cuerpo):
    assert cliente.post("/chat", json=cuerpo).status_code == 422


def test_chat_aplica_los_filtros(cliente):
    r = cliente.post("/chat", json={"pregunta": "Telconet", "filtros": {"ciudad": "CIUDAD INEXISTENTE"}})
    assert r.json()["modo"] == "rechazo"


def test_salud_y_pagina(cliente):
    assert cliente.get("/salud").json() == {"estado": "ok"}
    assert "Asistente del Observatorio EPN" in cliente.get("/").text


def test_pagina_grabada_no_deja_cerrar_la_etiqueta():
    html = pagina_grabada([{"pregunta": "q", "respuesta": "</script><b>x"}], "modelo", "22/12/2026")
    datos = re.search(r'<script id="grabadas" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(datos)["respuestas"][0]["respuesta"] == "</script><b>x"


def test_cuaderno_no_lleva_claves(cfg, monkeypatch):
    from dataclasses import replace
    nb = cuaderno(replace(cfg, llm_api_key="clave-secreta", pg_dsn="dsn-secreto"))
    codigo = nb["cells"][1]["source"]
    assert "secret" not in codigo.replace("userdata", "")
    z = zipfile.ZipFile(io.BytesIO(base64.b64decode(re.search(r'b64decode\("([^"]+)"', codigo).group(1))))
    nombres = z.namelist()
    assert not [n for n in nombres if ".env" in n or "traza" in n]
    assert "rag/datos/indice/vectores.npy" in nombres and "rag/src/rag/motor/__init__.py" in nombres
