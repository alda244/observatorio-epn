"""Muestras oficiales filtradas a sociedades de la cohorte."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path
from sqlalchemy import create_engine, text

from api.config import database_url
from api.releases.security import private_access
from api.routers.gold import prevent_caching

router = APIRouter(
    prefix="/v1/privado/empresas",
    dependencies=[Depends(private_access), Depends(prevent_caching)],
)


@router.get("/{expediente}/registros/{fuente}")
def company_records(expediente: Annotated[int, Path(ge=1)], fuente: Literal["sri", "sercop"]):
    """Consulta registros persistidos en PostgreSQL; ausencia no implica inactividad."""
    engine = create_engine(database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            rows = (
                connection.execute(
                    text("""SELECT datos, cobertura,
                (SELECT min(periodo) FROM public.registro_empresa_fuente WHERE fuente=:fuente)
                    AS cobertura_desde,
                (SELECT max(periodo) FROM public.registro_empresa_fuente WHERE fuente=:fuente)
                    AS cobertura_hasta,
                (SELECT count(*) FROM public.registro_empresa_fuente WHERE fuente=:fuente)
                    AS registros_cohorte
                FROM public.registro_empresa_fuente
                WHERE expediente=:expediente AND fuente=:fuente
                ORDER BY periodo NULLS LAST, clave LIMIT 1000"""),
                    {"expediente": expediente, "fuente": fuente},
                )
                .mappings()
                .all()
            )
    finally:
        engine.dispose()
    coverage = rows[0]["cobertura"] if rows else "sin_registros_vinculados"
    return {
        "fuente": fuente,
        "cobertura": coverage,
        "atribucion": "Servicio de Rentas Internas" if fuente == "sri" else "SERCOP Ecuador",
        "origen": "https://www.sri.gob.ec/datasets"
        if fuente == "sri"
        else "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos/api",
        "datos": [row["datos"] for row in rows],
        "truncado": len(rows) == 1000,
        "registros_cohorte": rows[0]["registros_cohorte"] if rows else 0,
        "cobertura_temporal": {
            "desde": rows[0]["cobertura_desde"],
            "hasta": rows[0]["cobertura_hasta"],
        }
        if rows
        else None,
    }
