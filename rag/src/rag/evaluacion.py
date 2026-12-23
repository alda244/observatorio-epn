"""Evaluación de la recuperación del prototipo.

Cada pregunta de referencia indica los expedientes que deben recuperarse
(``esperados`` o ``esperados_ciiu``; basta uno en el top k) o ``"rechazo": true`` cuando el asistente debe
responder que no hay dato publicado: preguntas fuera de alcance o sobre datos
que el Observatorio no tiene (``sin_dato``). Métricas:

- ``acierto@k``: fracción de preguntas con al menos un esperado en el top k.
- ``mrr``: media del inverso del rango del primer esperado.
- ``rechazo_correcto``: fracción de preguntas fuera de alcance rechazadas.
- ``sin_dato_correcto``: fracción de preguntas sobre datos no publicados rechazadas.
- ``falso_rechazo``: preguntas con respuesta que el umbral rechazó.
- ``por_tipo``: aciertos sobre total en cada tipo de pregunta.

Es la línea base del Sprint 2; RAGAS (fidelidad y pertinencia) se agrega en
el Sprint 3, cuando haya generación con LLM.
"""

from __future__ import annotations

import json
from pathlib import Path

from rag.config import RAIZ_REPO, Config
from rag.motor import SIN_DATO, Motor

PREGUNTAS = RAIZ_REPO / "rag/evaluacion/preguntas_referencia.json"
PREGUNTAS_DATOS = RAIZ_REPO / "rag/evaluacion/preguntas_datos.json"


def esperados_de(q: dict, empresas: list[dict]) -> set[str]:
    """Expedientes esperados: lista explícita y/o todos los del piloto que cumplen
    ``esperados_ciiu`` (prefijos) y, si se indica, ``esperados_ciudad``."""
    out = {str(e) for e in q.get("esperados", [])}
    prefijos = tuple(q.get("esperados_ciiu", []))
    if prefijos:
        ciudad = q.get("esperados_ciudad", "").upper()
        out |= {
            e["expediente"] for e in empresas
            if e["ciiu"].startswith(prefijos) and (not ciudad or e["ciudad"].strip().upper() == ciudad)
        }
    return out


def _tasa(ok: int, total: int) -> float | None:
    return round(ok / total, 3) if total else None


def _por_tipo(filas: list[dict]) -> dict[str, str]:
    out: dict[str, list[int]] = {}
    for f in filas:
        c = out.setdefault(f["tipo"], [0, 0])
        c[0] += f["ok"]
        c[1] += 1
    return {t: f"{ok}/{n}" for t, (ok, n) in out.items()}


def evaluar(cfg: Config, ruta_preguntas: str | None = None, salida: str | None = None) -> dict:
    preguntas = json.loads(Path(ruta_preguntas or PREGUNTAS).read_text(encoding="utf-8"))
    motor = Motor(cfg.sin_llm())  # mide la recuperación: el LLM no la cambia y cada llamada cuesta
    empresas = motor.cliente_b.empresas()
    k = cfg.top_k
    filas, rr, aciertos, con_resp, falsos = [], [], 0, 0, 0
    rechazos = {"fuera_de_alcance": [0, 0], "sin_dato": [0, 0]}  # [correctos, total]
    for q in preguntas:
        r = motor.responder(q["pregunta"], filtros=q.get("filtros"))
        # empresa:384 y perfil:384 cuentan como la misma empresa; las citas de cifras
        # (scvs:384:2025) no son fragmentos recuperados.
        recuperados = list(dict.fromkeys(c["frag_id"].split("#")[0].split(":", 1)[-1] for c in r.citas
                                         if not c["frag_id"].startswith("scvs:")))
        if q.get("rechazo"):
            tipo = q.get("tipo", "fuera_de_alcance")
            ok = r.modo == "rechazo"
            rechazos.setdefault(tipo, [0, 0])
            rechazos[tipo][0] += ok
            rechazos[tipo][1] += 1
            filas.append({"id": q["id"], "tipo": tipo, "ok": ok, "modo": r.modo})
            continue
        con_resp += 1
        esperados = esperados_de(q, empresas)
        rango = next((i for i, e in enumerate(recuperados, 1) if e in esperados), None)
        if r.modo == "rechazo":
            falsos += 1
        aciertos += rango is not None
        rr.append(1 / rango if rango else 0.0)
        filas.append({"id": q["id"], "tipo": q.get("tipo", ""), "ok": rango is not None, "rango": rango,
                      "modo": r.modo, "recuperados": recuperados})
    resumen = {
        "modelo_embeddings": cfg.modelo_embeddings,
        "umbral_similitud": cfg.umbral_similitud,
        "umbral_fuerte": cfg.umbral_fuerte,
        "k": k,
        "preguntas": len(preguntas),
        f"acierto@{k}": round(aciertos / con_resp, 3) if con_resp else None,
        "mrr": round(sum(rr) / len(rr), 3) if rr else None,
        "rechazo_correcto": _tasa(*rechazos["fuera_de_alcance"]),
        "sin_dato_correcto": _tasa(*rechazos["sin_dato"]),
        "falso_rechazo": falsos,
        "por_tipo": _por_tipo(filas),
    }
    res = {"resumen": resumen, "detalle": filas}
    _guardar(res, salida)
    return res


def _guardar(res: dict, salida: str | None) -> None:
    if salida:
        Path(salida).parent.mkdir(parents=True, exist_ok=True)
        Path(salida).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")


def evaluar_datos(cfg: Config, ruta_preguntas: str | None = None, salida: str | None = None) -> dict:
    """Consultas de datos (CU-08 y CU-09) contra la API de B.

    - ``agregado``: modo ``datos``, filtros iguales a ``filtros_esperados`` y el
      número de la respuesta igual al que la API da para esos filtros, pedido
      aparte (la referencia no depende de la interpretación del motor).
    - ``serie``: modo ``datos``, expediente y campo esperados, años de ``desde``
      a ``hasta`` y una cita por año con el archivo ``ranking_AAAA`` del año.
    - ``orientacion``: modo esperado (rechazo que orienta, no ``SIN_DATO``).
    - ``control``: preguntas que no deben ir al modo ``datos``.
    """
    preguntas = json.loads(Path(ruta_preguntas or PREGUNTAS_DATOS).read_text(encoding="utf-8"))
    motor = Motor(cfg.sin_llm())  # los conteos y las series no usan el LLM
    if not hasattr(motor.cliente_b, "contar"):
        raise SystemExit("evaluar --datos requiere la API de B (RAG_FUENTE_B=http)")
    filas = []
    for q in preguntas:
        r = motor.responder(q["pregunta"])
        c = r.consulta
        fallas: list[str] = []
        if q["tipo"] == "agregado":
            esperado = motor.cliente_b.contar(**q["filtros_esperados"])
            if r.modo != "datos":
                fallas.append(f"modo {r.modo}")
            if c.get("filtros") != q["filtros_esperados"]:
                fallas.append(f"filtros {c.get('filtros')}")
            if not r.cifras or r.cifras[0].get("conteo") != esperado:
                fallas.append(f"conteo distinto de {esperado}")
        elif q["tipo"] == "serie":
            anios = list(range(q["desde"], q["hasta"] + 1))
            if r.modo != "datos":
                fallas.append(f"modo {r.modo}")
            if c.get("expediente") != q["expediente"]:
                fallas.append(f"expediente {c.get('expediente')}")
            if c.get("campo") != q["campo"]:
                fallas.append(f"campo {c.get('campo')}")
            if [a for a in c.get("anios", []) if a in anios] != c.get("anios") or not c.get("anios"):
                fallas.append(f"años {c.get('anios')}")
            if any(f"ranking_{a}" not in (cita.get("fuente_url") or "")
                   for a, cita in zip(c.get("anios", []), r.citas, strict=False)):
                fallas.append("cita de otro año")
        elif q["tipo"] == "orientacion":
            if r.modo != q["modo_esperado"] or r.respuesta == SIN_DATO:
                fallas.append(f"modo {r.modo}")
        elif r.modo == q.get("modo_no_esperado"):
            fallas.append(f"modo {r.modo}")
        filas.append({"id": q["id"], "tipo": q["tipo"], "ok": not fallas, "modo": r.modo,
                      "consulta": c, "fallas": fallas, "latencia_ms": r.latencia_ms})
    lat = sorted(f["latencia_ms"] for f in filas if f["modo"] == "datos")
    resumen = {
        "fuente_b": cfg.fuente_b,
        "preguntas": len(preguntas),
        "correctas": sum(f["ok"] for f in filas),
        "por_tipo": _por_tipo(filas),
        "latencia_p50_ms": lat[len(lat) // 2] if lat else None,
        "latencia_max_ms": lat[-1] if lat else None,
    }
    res = {"resumen": resumen, "detalle": filas}
    _guardar(res, salida)
    return res
