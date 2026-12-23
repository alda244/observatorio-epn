"""Línea de comandos del prototipo.

    python -m rag ingesta [--reconstruir]
    python -m rag consulta "¿Qué empresas desarrollan software en Cuenca?" [--grupo TEC] [--json]
    python -m rag evaluar [--salida rag/evidencias/eval.json]
    python -m rag evaluar --datos [--salida rag/evidencias/eval_datos.json]
    python -m rag comparar-llm [--modelos rag/evaluacion/modelos_llm.json] [--salida rag/evidencias/llm] [--listar]
    python -m rag servir [--host 127.0.0.1] [--puerto 8002]
    python -m rag demo [--salida rag/datos/demo]
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from rag.config import Config, cargar_env


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="rag", description="Prototipo del asistente RAG del Observatorio EPN")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("ingesta", help="Construye o actualiza el índice")
    pi.add_argument("--reconstruir", action="store_true", help="Borra el índice y lo construye de cero")

    pc = sub.add_parser("consulta", help="Responde una pregunta con citas")
    pc.add_argument("pregunta")
    for f in ("grupo", "provincia", "ciudad", "tamano"):
        pc.add_argument(f"--{f}")
    pc.add_argument("--json", action="store_true")

    pe = sub.add_parser("evaluar", help="Evalúa la recuperación con las preguntas de referencia")
    pe.add_argument("--preguntas", default=None)
    pe.add_argument("--salida", default=None)
    pe.add_argument("--datos", action="store_true", help="Evalúa conteos y series (CU-08, CU-09) con la API de B")

    pl = sub.add_parser("comparar-llm", help="Compara modelos de lenguaje con las preguntas de referencia")
    pl.add_argument("--modelos", default=None)
    pl.add_argument("--preguntas", default=None)
    pl.add_argument("--salida", default=None, help="Ruta base; se escriben .json y .csv")
    pl.add_argument("--listar", action="store_true", help="Solo lista los ids que ofrece cada proveedor")

    ps = sub.add_parser("servir", help="Levanta la API /chat y la página de demostración")
    ps.add_argument("--host", default="127.0.0.1")
    ps.add_argument("--puerto", type=int, default=8002)

    pd = sub.add_parser("demo", help="Genera la página grabada y el cuaderno de Colab")
    pd.add_argument("--salida", default=None)

    a = p.parse_args(argv)
    cargar_env()
    cfg = Config()

    if a.cmd == "ingesta":
        from rag.pipeline import ingerir

        print(json.dumps(asdict(ingerir(cfg, reconstruir=a.reconstruir)), ensure_ascii=False, indent=2))
        return 0

    if a.cmd == "consulta":
        from rag.motor import Motor

        filtros = {k: getattr(a, k) for k in ("grupo", "provincia", "ciudad", "tamano") if getattr(a, k)}
        r = Motor(cfg).responder(a.pregunta, filtros=filtros or None)
        if a.json:
            print(json.dumps(asdict(r), ensure_ascii=False, indent=2))
        else:
            print(r.respuesta)
            if r.citas:
                print("\nFuentes:")
                for c in r.citas:
                    print(f"  [{c['n']}] {c['titulo']} · {c['fuente_tipo']} · {c['fuente_url']} · corte {c['fecha']}")
            for w in r.advertencias:
                print(f"\nAdvertencia: {w}")
            print(f"\n(modo {r.modo} · {r.latencia_ms} ms · traza {r.traza_id})")
        return 0

    if a.cmd == "evaluar":
        from rag.evaluacion import evaluar, evaluar_datos

        res = (evaluar_datos if a.datos else evaluar)(cfg, a.preguntas, a.salida)
        print(json.dumps(res["resumen"], ensure_ascii=False, indent=2))
        return 0

    if a.cmd == "comparar-llm":
        from rag.comparar_llm import comparar, listar_modelos

        if a.listar:
            print(json.dumps(listar_modelos(a.modelos), ensure_ascii=False, indent=2))
            return 0
        print(json.dumps(comparar(cfg, a.modelos, a.preguntas, a.salida), ensure_ascii=False, indent=2))
        return 0

    if a.cmd == "servir":
        import uvicorn

        from rag.servidor import crear_app

        uvicorn.run(crear_app(cfg), host=a.host, port=a.puerto)
        return 0

    if a.cmd == "demo":
        from rag.demo import generar

        print(json.dumps(generar(cfg, a.salida), ensure_ascii=False, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
