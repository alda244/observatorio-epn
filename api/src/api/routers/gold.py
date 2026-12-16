"""Authenticated private Gold consumption, with active and pinned releases."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy import text

from api.db import read_only_connection
from api.releases.security import ReleaseError, decode_cursor, private_access
from api.repositories.gold import (
    cohort_analysis,
    company_indicators,
    dataset_page,
    datasets,
    resolve_release,
)
from api.schemas.gold import (
    CohortAnalysis,
    GoldDatasetFilters,
    GoldDatasetPage,
    GoldIndicator,
    GoldPage,
)

ERRORS = {
    code: {"content": {"application/problem+json": {}}, "description": description}
    for code, description in [
        (400, "Parámetro inválido"),
        (401, "Credencial requerida"),
        (404, "Datos no disponibles"),
        (503, "Servicio no disponible"),
    ]
}


def prevent_caching(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(
    prefix="/v1/privado/gold",
    tags=["gold-privado"],
    responses=ERRORS,
    dependencies=[Depends(private_access), Depends(prevent_caching)],
)


@router.get("/releases/activo")
def active_release():
    with read_only_connection() as c:
        return resolve_release(c)


@router.get("/datasets")
def active_datasets():
    with read_only_connection() as c:
        release = resolve_release(c)
        return {"fingerprint": release["release_id"], "datos": datasets(c, release["release_id"])}


@router.get("/analisis/cohorte", response_model=CohortAnalysis)
def read_cohort_analysis(
    anio: Annotated[int, Query(ge=1)],
    concept: Annotated[str, Query(min_length=1, max_length=100)],
    scope: Annotated[str, Query(min_length=1, max_length=100)],
    unit: Annotated[str, Query(min_length=1, max_length=100)],
    panel: Literal["disponible", "comun_observado", "comun_variable"] = "disponible",
    huella: Annotated[str | None, Query(pattern=r"^[0-9a-f]{64}$")] = None,
):
    with read_only_connection() as c:
        release = resolve_release(c, huella)
        rows = cohort_analysis(
            c,
            release["release_key"],
            anio=anio,
            concept=concept,
            scope=scope,
            unit=unit,
            panel=panel,
        )
        if not rows:
            raise ReleaseError(404, "Concepto, alcance, unidad o ejercicio no disponible")
        return CohortAnalysis(
            fingerprint=release["release_id"],
            anio=anio,
            concept=concept,
            scope=scope,
            unit=unit,
            panel=panel,
            datos=rows,
        )


@router.get("/datasets/{dataset}/datos", response_model=GoldDatasetPage)
def active_dataset_page(
    dataset: Annotated[str, Path(pattern=r"^[a-z][a-z0-9_]*$")],
    filters: Annotated[GoldDatasetFilters, Query()],
):
    with read_only_connection() as c:
        scope = decode_cursor(filters.cursor).get("scope") if filters.cursor else None
        if filters.cursor and (
            not isinstance(scope, dict) or not isinstance(scope.get("release"), str)
        ):
            raise ReleaseError(400, "Cursor Gold inválido")
        pinned = scope["release"] if scope else None
        fingerprint = resolve_release(c, pinned)["release_id"]
        return dataset_page(c, fingerprint, dataset, filters.limit, filters.cursor)


@router.get("/{huella}/datasets/{dataset}/datos", response_model=GoldDatasetPage)
def pinned_dataset_page(
    huella: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
    dataset: Annotated[str, Path(pattern=r"^[a-z][a-z0-9_]*$")],
    filters: Annotated[GoldDatasetFilters, Query()],
):
    with read_only_connection() as c:
        resolve_release(c, huella)
        return dataset_page(c, huella, dataset, filters.limit, filters.cursor)


def indicators(c, fingerprint, expediente, anio):
    rows = company_indicators(c, fingerprint, expediente, anio)
    if not rows:
        raise ReleaseError(404, "Empresa/año no disponible en este release Gold")
    return GoldPage(
        fingerprint=fingerprint,
        expediente=expediente,
        anio=anio,
        datos=[GoldIndicator.model_validate(row) for row in rows],
    )


@router.get("/empresas/{expediente}/indicadores", response_model=GoldPage)
def active_company_indicators(
    expediente: Annotated[int, Path(ge=1)],
    anio: Annotated[int, Query(ge=1)],
):
    with read_only_connection() as c:
        return indicators(c, resolve_release(c)["release_id"], expediente, anio)


@router.get("/{huella}/empresas/{expediente}/indicadores", response_model=GoldPage)
def read_gold_indicators(
    huella: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
    expediente: Annotated[int, Path(ge=1)],
    anio: Annotated[int, Query(ge=1)],
) -> GoldPage:
    with read_only_connection() as c:
        return indicators(c, huella, expediente, anio)


@router.get("/contexto")
def economic_context(
    anio: Annotated[int, Query(ge=2012, le=2025)],
    actividad: Annotated[str, Query(pattern="^[A-Z]$|^TOTAL$")] = "TOTAL",
):
    """Series BCE y estadísticas REEM nacionales o provinciales por actividad."""
    import json

    from api.config import ranking_manifest

    survey = None
    artifact = ranking_manifest().parents[1] / "plata/historico/inec/enesem/2024.json"
    if anio == 2024 and artifact.is_file():
        survey = json.loads(artifact.read_text())
        # ENESEM is a separate INEC survey, outside the active Gold release.
        survey["datos"] = survey["datos"].get(actividad)
        survey["actividad"] = actividad
    with read_only_connection() as c:
        release = resolve_release(c)
        params = {"key": release["release_key"], "anio": anio, "actividad": actividad}
        inec = c.execute(
            text("""
            SELECT actividad,territorio,variable,unit,population,value_repr,
                   nonmissing,missing,invalid,aggregation_level
            FROM public.v_gold_reem_estadistica WHERE release_key=:key AND anio=:anio
              AND actividad=:actividad
            ORDER BY variable,aggregation_level,population,territorio
        """),
            params,
        ).mappings()
        bce = c.execute(
            text("""
            SELECT series_id,periodo,"Variable" AS variable,unit,valor,
                   price_basis,population,statistical_eligible,series_key_ambiguous
            FROM public.v_gold_bce_serie WHERE release_key=:key AND anio=:anio
            ORDER BY series_id,periodo,artifact_row
        """),
            params,
        ).mappings()
        return dict(
            anio=anio,
            release_id=release["release_id"],
            inec=[dict(r) for r in inec],
            enesem=survey,
            bce=[dict(r) for r in bce],
        )
