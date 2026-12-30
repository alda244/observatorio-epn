"""Contexto nacional independiente de los releases Gold."""

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from api.db import read_only_connection
from api.releases.security import private_access
from api.routers.gold import prevent_caching

router = APIRouter(
    prefix="/v1/privado/bce", dependencies=[Depends(private_access), Depends(prevent_caching)]
)


class PibAnual(BaseModel):
    anio: int
    millones_usd: Decimal
    metodo: Literal["anual", "anual_provisional", "suma_trimestral_bruta"]
    fuentes: list[dict[str, str]]


@router.get("/pib-nominal")
def annual_pib() -> list[PibAnual]:
    """PIB a precios corrientes. En 2025 se suman los cuatro trimestres sin ajuste estacional."""
    with read_only_connection() as connection:
        rows = connection.execute(
            text(
                "SELECT anio, millones_usd, metodo, fuentes "
                "FROM public.v_bce_pib_anual ORDER BY anio"
            )
        )
        return [PibAnual.model_validate(row) for row in rows.mappings()]
