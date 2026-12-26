import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from api.config import ROOT, setting
from api.errors import problem
from api.releases.router import make_router
from api.releases.security import ReleaseError
from api.routers import bce, companies, gold, registros

logger = logging.getLogger("api")


def _warm_caches() -> None:
    """Precalcula en segundo plano las distribuciones por versión Gold que más tardan en frío
    (evolución sectorial, ventas por sector); un fallo solo deja la caché fría."""
    from api.repositories.analytics import warm_caches

    try:
        warm_caches()
    except Exception as exc:  # noqa: BLE001
        logger.warning("cache_warmup_failed type=%s", type(exc).__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if setting("API_WARM_CACHE", "1") == "1":
        threading.Thread(target=_warm_caches, name="cache-warmup", daemon=True).start()
    yield


app = FastAPI(title="Observatorio EPN", version="1.38.0", lifespan=lifespan)
# El portal es del mismo origen: sin CORS. Cabeceras defensivas en todas las respuestas; la CSP
# solo en el portal, porque /docs carga Swagger UI desde su CDN.
PORTAL_CSP = (
    "default-src 'self'; img-src 'self' https: data:; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; "
    "base-uri 'none'; form-action 'self'"
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    if request.url.path == "/portal":
        response.headers["Content-Security-Policy"] = PORTAL_CSP
    return response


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
    # Solo la clase y el SQLSTATE: el mensaje puede contener SQL, parámetros o datos.
    logger.warning(
        "database_error path=%s type=%s sqlstate=%s",
        request.url.path,
        type(getattr(exc, "orig", None) or exc).__name__,
        getattr(getattr(exc, "orig", None), "sqlstate", None),
    )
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
