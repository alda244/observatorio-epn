from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from api.config import ROOT
from api.errors import problem
from api.releases.router import make_router
from api.releases.security import ReleaseError
from api.routers import bce, companies, gold, registros

app = FastAPI(title="Observatorio EPN", version="1.25.0")
app.include_router(companies.router)
app.include_router(make_router())
app.include_router(make_router(private=True))
app.include_router(gold.router)
app.include_router(bce.router)
app.include_router(registros.router)


@app.exception_handler(RequestValidationError)
async def invalid_parameter(request: Request, exc: RequestValidationError) -> JSONResponse:
    detail = "; ".join(f"{error['loc'][-1]}: {error['msg']}" for error in exc.errors())
    return problem(400, "Parámetro inválido", detail, request.url.path)


@app.exception_handler(ReleaseError)
async def release_error(request: Request, exc: ReleaseError) -> JSONResponse:
    response = problem(exc.status, "Error de release", exc.detail, request.url.path)
    if exc.status == 401:
        response.headers["WWW-Authenticate"] = "Bearer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(SQLAlchemyError)
async def database_unavailable(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    return problem(
        503, "Servicio no disponible", "No se pudo consultar el producto de datos", request.url.path
    )


@app.exception_handler(OSError)
async def storage_unavailable(request: Request, exc: OSError) -> JSONResponse:
    return problem(
        503, "Distribución no disponible", "No se pudo verificar el objeto", request.url.path
    )


@app.get("/portal", include_in_schema=False)
def portal():
    return FileResponse(
        ROOT / "portal-datos/index.html",
        media_type="text/html",
        headers={"Cache-Control": "no-cache"},
    )
