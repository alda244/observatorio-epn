"""Demostración sin el computador de desarrollo: página grabada y cuaderno de Colab.

``python -m rag demo`` escribe en ``rag/datos/demo``:

- ``asistente_grabado.html``: respuestas reales ya generadas; abre en un celular sin conexión.
- ``asistente_colab.ipynb``: el asistente completo (código, índice y empresas) para
  ejecutarlo en Google Colab. No incluye claves: se leen de los secretos de Colab.
"""

from __future__ import annotations

import base64
import io
import json
import zipfile
from datetime import date
from pathlib import Path

from rag.config import RAIZ_REPO, Config
from rag.motor import Motor
from rag.servidor import PAGINA, a_contrato

PREGUNTAS = RAIZ_REPO / "rag/evaluacion/preguntas_demo.json"
MARCA = '<script id="grabadas" type="application/json">null</script>'


def pagina_grabada(respuestas: list[dict], modelo: str, fecha: str) -> str:
    datos = json.dumps({"fecha": fecha, "modelo": modelo, "respuestas": respuestas}, ensure_ascii=False)
    datos = datos.replace("<", "\\u003c")  # el texto del modelo no puede cerrar la etiqueta
    html = PAGINA.read_text(encoding="utf-8")
    if MARCA not in html:
        raise ValueError("la página no tiene la marca de las respuestas grabadas")
    return html.replace(MARCA, MARCA.replace("null", datos))


def paquete(cfg: Config) -> bytes:
    """Zip con lo mínimo para consultar. Lista cerrada de archivos: ``rag/.env`` nunca entra."""
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((RAIZ_REPO / "rag/src/rag").rglob("*")):
            if f.suffix in {".py", ".html"}:
                z.write(f, f.relative_to(RAIZ_REPO).as_posix())
        for nombre in ("indice.json", "fragmentos.jsonl", "vectores.npy"):
            z.write(cfg.indice / nombre, f"rag/datos/indice/{nombre}")
        z.write(cfg.fuente_empresas, "etl/datos/universo/2025/piloto_500.csv")
        z.write(cfg.fichas, "etl/seed/profiles.csv")
    return memoria.getvalue()


CELDA_PREPARAR = '''#@title 1. Preparar el asistente (una vez por sesión, tarda unos minutos)
import base64, io, os, sys, zipfile
from google.colab import userdata

zipfile.ZipFile(io.BytesIO(base64.b64decode("__PAQUETE__"))).extractall("observatorio")
os.environ.update(__VARIABLES__)
os.environ["OPENAI_API_KEY"] = userdata.get("OPENAI_API_KEY")
sys.path.insert(0, "observatorio/rag/src")

from rag.config import Config
from rag.motor import Motor

motor = Motor(Config())
print("Listo. Ejecute la celda 2.")
'''

CELDA_PREGUNTAR = '''#@title 2. Preguntar
pregunta = "¿Qué hace Telconet?" #@param {type:"string"}
import re
from IPython.display import Markdown, display

r = motor.responder(pregunta)
usadas = {int(n) for n in re.findall(r"\\[(\\d+)\\]", r.respuesta)}
lineas = [r.respuesta]
if r.modo != "rechazo":
    lineas += [f"> **Advertencia:** {a}" for a in r.advertencias]
lineas += [f"[{c['n']}] {c['titulo']} · {c['fuente_url']} · corte {c['fecha']}" for c in r.citas if c["n"] in usadas]
lineas.append(f"*Modo {r.modo} · {r.latencia_ms / 1000:.1f} s*")
display(Markdown("\\n\\n".join(lineas)))
'''


def cuaderno(cfg: Config) -> dict:
    variables = {
        "RAG_EMBEDDINGS": cfg.modelo_embeddings,
        "RAG_UMBRAL_SIMILITUD": str(cfg.umbral_similitud),
        "RAG_UMBRAL_FUERTE": str(cfg.umbral_fuerte),
        "RAG_UMBRAL_PERFIL": "" if cfg.umbral_perfil is None else str(cfg.umbral_perfil),
        "RAG_LLM_BASE_URL": cfg.llm_base_url,
        "RAG_LLM_MODELO": cfg.llm_modelo,
        "RAG_LLM_CLAVE_ENV": "OPENAI_API_KEY",
    }
    preparar = (CELDA_PREPARAR.replace("__VARIABLES__", json.dumps(variables))
                .replace("__PAQUETE__", base64.b64encode(paquete(cfg)).decode()))
    texto = ("# Asistente del Observatorio EPN\n\nAntes de empezar: en el panel **Secretos** (ícono de llave) se crea "
             "`OPENAI_API_KEY` y se activa el acceso del cuaderno. Las preguntas se envían a OpenAI: "
             "no escribir datos personales.")

    def celda(codigo: str) -> dict:
        return {"cell_type": "code", "execution_count": None, "metadata": {"cellView": "form"},
                "outputs": [], "source": codigo}

    return {
        "nbformat": 4, "nbformat_minor": 0,
        "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3"}, "colab": {"provenance": []}},
        "cells": [{"cell_type": "markdown", "metadata": {}, "source": texto}, celda(preparar), celda(CELDA_PREGUNTAR)],
    }


def generar(cfg: Config, salida: str | Path | None = None) -> dict:
    carpeta = Path(salida or RAIZ_REPO / "rag/datos/demo")
    motor = Motor(cfg)
    respuestas = []
    for q in json.loads(PREGUNTAS.read_text(encoding="utf-8")):
        r = motor.responder(q)
        if r.modo == "extractivo":
            raise RuntimeError(f"sin LLM en '{q}': {'; '.join(r.advertencias)}")
        respuestas.append({"pregunta": q, **a_contrato(r)})
    carpeta.mkdir(parents=True, exist_ok=True)
    html, nb = carpeta / "asistente_grabado.html", carpeta / "asistente_colab.ipynb"
    html.write_text(pagina_grabada(respuestas, cfg.llm_modelo, date.today().strftime("%d/%m/%Y")), encoding="utf-8")
    nb.write_text(json.dumps(cuaderno(cfg), ensure_ascii=False), encoding="utf-8")
    return {"pagina": str(html), "cuaderno": str(nb), "modos": [(r["pregunta"], r["modo"]) for r in respuestas]}
