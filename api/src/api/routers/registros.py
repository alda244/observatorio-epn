"""Muestras oficiales filtradas a sociedades de la cohorte."""

import json
from typing import Annotated, Literal

import pyarrow.parquet as pq
from fastapi import APIRouter, Depends, Path

from api.config import ranking_manifest
from api.releases.security import ReleaseError, private_access
from api.routers.gold import prevent_caching

router = APIRouter(
    prefix="/v1/privado/empresas",
    dependencies=[Depends(private_access), Depends(prevent_caching)],
)


@router.get("/{expediente}/registros/{fuente}")
def company_records(expediente: Annotated[int, Path(ge=1)], fuente: Literal["sri", "sercop"]):
    """Muestra parcial. La ausencia de filas no significa ausencia de actividad."""
    folder = ranking_manifest().parents[1] / "plata/historico"
    path = folder / fuente / "cohorte.parquet"
    if not path.is_file():
        raise ReleaseError(503, "Muestra pendiente de integración")
    provenance = (
        (pq.read_metadata(path).metadata or {}).get(b"observatorio.provenance", b"{}").decode()
    )
    scope = json.loads(provenance).get("scope", "cobertura_parcial_cohorte")
    table = pq.read_table(path, filters=[("expediente", "=", expediente)])
    rows = table.to_pylist()
    for row in rows:
        if fuente == "sercop":
            row["monto_usd"] = str(row["monto_usd"])
    return {
        "fuente": fuente,
        "cobertura": scope,
        "atribucion": "Servicio de Rentas Internas" if fuente == "sri" else "SERCOP Ecuador",
        "origen": "https://www.sri.gob.ec/datasets"
        if fuente == "sri"
        else "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos/api",
        "datos": rows,
    }
