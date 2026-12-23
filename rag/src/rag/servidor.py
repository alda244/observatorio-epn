"""API HTTP del asistente: ``POST /chat``, ``GET /salud`` y la página de demostración.

Sigue ``contracts/openapi.yaml``. El motor se carga una sola vez, al arrancar.

    python -m rag servir            # http://127.0.0.1:8002
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from rag.config import Config
from rag.motor import Motor, Respuesta

PAGINA = Path(__file__).parent / "web/index.html"
CAMPOS_RESPUESTA = ("traza_id", "respuesta", "modo", "citas", "cifras", "advertencias", "latencia_ms")
CAMPOS_CITA = ("n", "titulo", "fuente_url", "fuente_tipo", "fecha", "origen")


class Filtros(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grupo: str | None = None
    tamano: str | None = None
    provincia: str | None = None
    ciudad: str | None = None


class Pregunta(BaseModel):
    pregunta: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
    filtros: Filtros | None = None


def a_contrato(r: Respuesta) -> dict:
    """La respuesta del motor con los campos del contrato, sin los internos de la traza."""
    d = {c: getattr(r, c) for c in CAMPOS_RESPUESTA}
    d["citas"] = [{c: cita[c] for c in CAMPOS_CITA if c in cita} for cita in r.citas]
    return d


def crear_app(cfg: Config | None = None, motor: Motor | None = None) -> FastAPI:
    @asynccontextmanager
    async def ciclo(app: FastAPI):
        app.state.motor = motor or Motor(cfg or Config())
        yield

    app = FastAPI(title="Asistente del Observatorio EPN", lifespan=ciclo)

    # Función síncrona: FastAPI la ejecuta en un hilo y una consulta no bloquea a las demás.
    @app.post("/chat")
    def chat(p: Pregunta, request: Request) -> dict:
        filtros = p.filtros.model_dump(exclude_none=True) if p.filtros else None
        return a_contrato(request.app.state.motor.responder(p.pregunta, filtros=filtros or None))

    @app.get("/salud")
    def salud() -> dict:
        return {"estado": "ok"}

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def pagina() -> str:
        return PAGINA.read_text(encoding="utf-8")

    return app
