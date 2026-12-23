"""RAGAS sobre las respuestas de la comparación de LLM.

Lee los CSV de ``comparar-llm`` y califica cada respuesta generada por un LLM
con tres métricas de RAGAS [14]:

- ``faithfulness``: afirmaciones de la respuesta respaldadas por el contexto.
- ``answer_relevancy``: pertinencia de la respuesta a la pregunta.
- ``context_precision``: fragmentos recuperados útiles para la respuesta. Mide la
  recuperación, que es la misma para todos los modelos, así que se calcula solo
  con las respuestas del conjunto indicado en ``--precision-con``.

El contexto de cada pregunta se reconstruye con la misma recuperación que vio el
LLM: los cinco fragmentos y, si la pregunta pide cifras, las cifras de B. Las
respuestas que son solo la frase de rechazo no se califican: no tienen
afirmaciones que verificar.

El juez es un LLM que no compite en la comparación (por defecto, Claude Sonnet 5.5),
para que ningún candidato se califique a sí mismo. Los embeddings son BGE-M3, los
mismos del índice.

Se ejecuta en un entorno aparte, porque RAGAS trae dependencias que chocan con
las del asistente::

    rag/.venv-ragas/Scripts/python.exe -m rag.ragas_llm \\
        --respuestas "Claude Haiku 5.5 (Anthropic)=rag/evidencias/llm_haiku55.csv" \\
        --salida rag/evidencias/ragas
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path

from rag.config import Config, cargar_env
from rag.motor import SIN_DATO, Motor, Resultado, contexto_llm

JUEZ = "claude-sonnet-5-5"
ESFUERZO_JUEZ = "low"
PRECIO_JUEZ = (2.00, 10.00)  # USD por millón de tokens de entrada y de salida


def _contexto(motor: Motor, pregunta: str) -> list[str]:
    """Los fragmentos y las cifras que recibió el LLM para esta pregunta."""
    r = motor.responder(pregunta)
    textos = {f.frag_id: f for f in motor.frag}
    # Las citas de cifras (scvs:384:2025) no son fragmentos: van en el bloque de cifras.
    recuperados = [Resultado(textos[c["frag_id"]], 0.0, 0.0, 0.0) for c in r.citas if c["frag_id"] in textos]
    return contexto_llm(recuperados, r.cifras)


def _juez():
    from langchain_anthropic import ChatAnthropic
    from ragas.llms import LangchainLLMWrapper

    # Sin temperatura: los modelos actuales de Claude solo aceptan la de defecto.
    llm = ChatAnthropic(model=JUEZ, max_tokens=8000, temperature=None,
                        output_config={"effort": ESFUERZO_JUEZ})

    def terminado(resultado) -> bool:
        # RAGAS solo reconoce los códigos de OpenAI ("stop"); Claude termina con
        # "end_turn". Una respuesta cortada por max_tokens sigue contando como error.
        for g in resultado.flatten():
            meta = g.generations[0][0].message.response_metadata
            if meta.get("stop_reason") not in ("end_turn", "stop_sequence"):
                return False
        return True

    return LangchainLLMWrapper(llm, bypass_temperature=True, is_finished_parser=terminado)


def _embeddings(modelo: str):
    from ragas.embeddings import BaseRagasEmbeddings
    from sentence_transformers import SentenceTransformer

    class BGE(BaseRagasEmbeddings):
        def __init__(self) -> None:
            super().__init__()
            self.m = SentenceTransformer(modelo)

        def embed_query(self, text: str) -> list[float]:
            return self.m.encode(text, normalize_embeddings=True).tolist()

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return self.m.encode(texts, normalize_embeddings=True).tolist()

        async def aembed_query(self, text: str) -> list[float]:
            return self.embed_query(text)

        async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
            return self.embed_documents(texts)

    return BGE()


def _prom(valores: list[float]) -> float | None:
    v = [x for x in valores if x is not None and not math.isnan(x)]
    return round(sum(v) / len(v), 3) if v else None


def _puntuar(metrica, muestra, uso) -> float | None:
    """Un puntaje, con reintentos; ``None`` si el juez falla tres veces."""
    import asyncio

    for intento in range(3):
        try:
            v = asyncio.run(asyncio.wait_for(metrica.single_turn_ascore(muestra, callbacks=[uso]), 180))
            return None if v is None or math.isnan(v) else round(float(v), 3)
        except Exception as e:  # noqa: BLE001 - se informa y se reintenta
            print(f"    {metrica.name}: {type(e).__name__} (intento {intento + 1})", flush=True)
    return None


def calificar(conjuntos: dict[str, Path], salida: Path, precision_con: str | None,
              limite: int | None = None) -> dict:
    # Se califica una respuesta a la vez: evaluate() de RAGAS, en paralelo, se
    # bloqueó en Windows al combinar el juez con los embeddings locales.
    from langchain_core.callbacks import UsageMetadataCallbackHandler
    from ragas import SingleTurnSample
    from ragas.metrics import Faithfulness, LLMContextPrecisionWithoutReference, ResponseRelevancy

    cfg = Config()
    motor = Motor(cfg.sin_llm())  # reconstruye el contexto; no vuelve a llamar al LLM evaluado
    juez, emb = _juez(), _embeddings(cfg.modelo_embeddings)
    uso = UsageMetadataCallbackHandler()
    contextos: dict[str, list[str]] = {}
    resumen, filas, reanudadas = [], [], 0
    # Reanudación: los puntajes completos de una corrida anterior con la misma salida
    # se reutilizan, para no pagar dos veces al juez si la corrida se corta.
    ruta_csv = salida.with_suffix(".csv")
    previas = _filas_previas(ruta_csv)
    salida.parent.mkdir(parents=True, exist_ok=True)
    # Todo lo calculado, previo y nuevo; el CSV se reescribe completo tras cada respuesta.
    estado = {k: {"modelo": k[0], "id": k[1], **v} for k, v in previas.items()}
    for nombre, ruta in conjuntos.items():
        respuestas = [r for r in csv.DictReader(ruta.open(encoding="utf-8"))
                      if r["modelo"] == nombre and r["modo"] == "llm" and r["respuesta"].strip() != SIN_DATO]
        respuestas = respuestas[:limite] if limite else respuestas
        metricas = {"faithfulness": Faithfulness(llm=juez),
                    "answer_relevancy": ResponseRelevancy(llm=juez, embeddings=emb, strictness=3)}
        if nombre == precision_con:
            metricas["context_precision"] = LLMContextPrecisionWithoutReference(llm=juez)
        puntajes: dict[str, list[float | None]] = {k: [] for k in metricas}
        for n, r in enumerate(respuestas, 1):
            fila = {"modelo": nombre, "id": r["id"], "pregunta": r["pregunta"]}
            previa = previas.get((nombre, r["id"]), {})
            if all(previa.get(k) is not None for k in metricas):
                fila.update({k: previa[k] for k in metricas})
                origen = " (reanudada)"
                reanudadas += 1
            else:
                ctx = contextos.setdefault(r["pregunta"], _contexto(motor, r["pregunta"]))
                muestra = SingleTurnSample(user_input=r["pregunta"], response=r["respuesta"],
                                           retrieved_contexts=ctx)
                for k, m in metricas.items():
                    fila[k] = _puntuar(m, muestra, uso)
                origen = ""
            for k in metricas:
                puntajes[k].append(fila[k])
            filas.append(fila)
            estado[(nombre, r["id"])] = fila
            _guardar_csv(ruta_csv, estado.values())
            print(f"  {nombre} {n}/{len(respuestas)} {r['id']}{origen}: "
                  + ", ".join(f"{k} {fila[k]}" for k in metricas), flush=True)
        resumen.append({
            "modelo": nombre,
            "respuestas": len(respuestas),
            **{k: _prom(v) for k, v in puntajes.items()},
            "sin_puntaje": {k: sum(x is None for x in v) for k, v in puntajes.items()},
        })
    tokens = {m: {"entrada": u.get("input_tokens", 0), "salida": u.get("output_tokens", 0)}
              for m, u in uso.usage_metadata.items()}
    costo = sum(t["entrada"] * PRECIO_JUEZ[0] + t["salida"] * PRECIO_JUEZ[1] for t in tokens.values()) / 1e6
    out = {"juez": JUEZ, "esfuerzo_juez": ESFUERZO_JUEZ, "embeddings": cfg.modelo_embeddings,
           "tokens_juez": tokens, "costo_juez_usd": round(costo, 2),
           "reanudadas": reanudadas, "modelos": resumen}
    salida.with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


COLUMNAS = ["modelo", "id", "pregunta", "faithfulness", "answer_relevancy", "context_precision"]


def _filas_previas(ruta: Path) -> dict[tuple[str, str], dict]:
    """Puntajes de una corrida anterior: (modelo, id) -> {pregunta, métrica: valor o None}."""
    if not ruta.exists():
        return {}
    out = {}
    for f in csv.DictReader(ruta.open(encoding="utf-8")):
        out[(f["modelo"], f["id"])] = {"pregunta": f["pregunta"]} | {
            k: (float(v) if v not in ("", "None") else None)
            for k, v in f.items() if k in COLUMNAS[3:]
        }
    return out


def _guardar_csv(ruta: Path, filas) -> None:
    tmp = ruta.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(filas)
    tmp.replace(ruta)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--respuestas", action="append", required=True,
                   help='"Nombre del modelo=ruta del CSV de comparar-llm"; se repite por modelo')
    p.add_argument("--salida", default="rag/evidencias/ragas")
    p.add_argument("--precision-con", help="Modelo con el que se calcula context_precision")
    p.add_argument("--limite", type=int, help="Califica solo las primeras N respuestas (prueba)")
    a = p.parse_args()
    os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")  # sin telemetría de RAGAS
    cargar_env()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Falta ANTHROPIC_API_KEY para el juez")
    conjuntos = dict(x.split("=", 1) for x in a.respuestas)
    print(json.dumps(calificar({k: Path(v) for k, v in conjuntos.items()}, Path(a.salida),
                               a.precision_con, a.limite), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
