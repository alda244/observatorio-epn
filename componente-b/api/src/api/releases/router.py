import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from api.releases import repository as repo
from api.releases.schemas import (
    CatalogFilters,
    CatalogPage,
    DataPage,
    Distribution,
    Filters,
    FinancialPage,
    Format,
    IndicatorPage,
    Metadata,
    MetadataFilters,
    VersionFilters,
    VersionPage,
    financial,
)
from api.releases.security import ReleaseError, private_access, public_access
from api.releases.storage import MEDIA, chunks, verified_file

Dataset = Annotated[str, Path(pattern=r"^[A-Za-z0-9_.-]{1,120}$")]
ERRORS = {
    n: {"description": description, "content": {"application/problem+json": {}}}
    for n, description in [
        (400, "Parámetro inválido"),
        (401, "Credencial requerida"),
        (404, "Versión no disponible"),
        (503, "Recurso no disponible"),
    ]
}


def make_router(private=False):
    prefix = "/v1/privado" if private else "/v1"
    dependency = private_access if private else public_access
    router = APIRouter(
        prefix=prefix,
        tags=["releases-privados" if private else "releases-publicos"],
        responses=ERRORS,
    )
    Access = Annotated[str, Depends(dependency)]

    def pin(filters, version):
        if filters.grupo is not None or filters.en_piloto is not None or filters.cursor:
            raise ReleaseError(
                400, "Esta operación consume la distribución completa de una versión"
            )
        if filters.release_id and filters.release_id != version:
            raise ReleaseError(400, "Versiones contradictorias")
        return filters.model_copy(update={"release_id": version})

    def headers(response, release_id):
        response.headers["X-Release-ID"] = str(release_id)
        response.headers["Cache-Control"] = "private, no-store" if private else "no-store"

    def describe(dataset, filters, access, response):
        r, generation, objects = repo.metadata(access, dataset, filters)
        manifest = r["manifest"]
        inp = manifest["input"]
        contract = inp["contract"]
        provenance = {
            "institution": contract["institution"],
            "source_url": contract["resource_url"],
            "resource_id": inp["resource_id"],
            "sha256": inp["sha256"],
            "edition_id": inp["edition_id"],
            "execution_id": inp["execution_id"],
            "contract_version": contract["contract_version"],
            "build_id": manifest["identity"]["build"],
            "currency": contract["currency"],
            "unit": contract["unit"],
            "reuse_status": contract["reuse_status"],
            "license_id": contract["license_id"],
        }
        headers(response, r["release_id"])
        return Metadata(
            release_id=r["release_id"],
            dataset_id=dataset,
            periodo=r["period"],
            poblacion=r["population"],
            kind=r["kind"],
            rows=r["record_count"],
            generation=generation,
            quality_approved=manifest["quality_approved"],
            publication_eligible=manifest["publication_eligible"],
            provenance=provenance,
            distributions=[
                Distribution(
                    format=o["format"],
                    bytes=o["bytes"],
                    sha256=o["sha256"],
                    media_type=MEDIA[o["format"]],
                )
                for o in objects
                if o["format"] in MEDIA
            ],
        )

    def get_page(dataset, filters, access, response, kind="data", entity=None):
        result, r = repo.page(access, dataset, filters, entity)
        if kind != "data":
            if r["kind"] != "scvs_financial":
                raise ReleaseError(404, "Producto financiero no disponible")
            result["datos"] = [financial(row) for row in result["datos"]]
            if kind == "indicators":
                result["datos"] = [
                    row.model_dump(include={"expediente", "anio", "grupo", "indicadores"})
                    for row in result["datos"]
                ]
        if entity and not result["datos"]:
            raise ReleaseError(404, "Empresa no encontrada en esta versión")
        headers(response, result["release_id"])
        model = (
            DataPage if kind == "data" else FinancialPage if kind == "financial" else IndicatorPage
        )
        return model.model_validate(result)

    @router.get("/datasets", response_model=CatalogPage)
    def catalog(access: Access, filters: Annotated[CatalogFilters, Query()]):
        return {"datos": repo.catalog(access)}

    @router.get("/datasets/{dataset}/versiones", response_model=VersionPage)
    def versions(dataset: Dataset, filters: Annotated[VersionFilters, Query()], access: Access):
        return repo.versions(access, dataset, filters)

    @router.get("/datasets/{dataset}/metadatos", response_model=Metadata)
    def metadata(
        dataset: Dataset,
        filters: Annotated[MetadataFilters, Query()],
        access: Access,
        response: Response,
    ):
        return describe(dataset, filters, access, response)

    @router.get("/datasets/{dataset}/versiones/{version}", response_model=Metadata)
    def version(
        dataset: Dataset,
        version: UUID,
        filters: Annotated[MetadataFilters, Query()],
        access: Access,
        response: Response,
    ):
        return describe(dataset, pin(filters, version), access, response)

    @router.get("/datasets/{dataset}/datos", response_model=DataPage)
    def data(
        dataset: Dataset, filters: Annotated[Filters, Query()], access: Access, response: Response
    ):
        return get_page(dataset, filters, access, response)

    @router.get("/datasets/{dataset}/versiones/{version}/datos", response_model=DataPage)
    def version_data(
        dataset: Dataset,
        version: UUID,
        filters: Annotated[Filters, Query()],
        access: Access,
        response: Response,
    ):
        if filters.release_id and filters.release_id != version:
            raise ReleaseError(400, "Versiones contradictorias")
        return get_page(
            dataset, filters.model_copy(update={"release_id": version}), access, response
        )

    @router.get("/datasets/{dataset}/finanzas", response_model=FinancialPage)
    def finance(
        dataset: Dataset, filters: Annotated[Filters, Query()], access: Access, response: Response
    ):
        return get_page(dataset, filters, access, response, "financial")

    @router.get("/datasets/{dataset}/indicadores", response_model=IndicatorPage)
    def indicators(
        dataset: Dataset, filters: Annotated[Filters, Query()], access: Access, response: Response
    ):
        return get_page(dataset, filters, access, response, "indicators")

    @router.get("/empresas/{expediente}/finanzas", response_model=FinancialPage)
    def company(
        expediente: Annotated[int, Path(ge=1)],
        filters: Annotated[Filters, Query()],
        access: Access,
        response: Response,
    ):
        return get_page("scvs.financial.cohort", filters, access, response, "financial", expediente)

    @router.get(
        "/datasets/{dataset}/versiones/{version}/descargas/{formato}",
        response_class=StreamingResponse,
        responses={
            200: {
                "content": {
                    v: {"schema": {"type": "string", "format": "binary"}} for v in MEDIA.values()
                }
            }
        },
    )
    def download(
        dataset: Dataset,
        version: UUID,
        formato: Format,
        filters: Annotated[MetadataFilters, Query()],
        access: Access,
    ):
        r, obj = repo.distribution(access, dataset, pin(filters, version), formato)
        stream = verified_file(obj)
        suffix = {"dictionary": "dictionary.json", "methodology": "methodology.json"}.get(
            formato, formato
        )
        return StreamingResponse(
            chunks(stream),
            media_type=MEDIA[formato],
            background=BackgroundTask(stream.close),
            headers={
                "X-Release-ID": str(r["release_id"]),
                "X-Checksum-SHA256": obj["sha256"],
                "ETag": '"' + obj["sha256"] + '"',
                "Content-Length": str(obj["bytes"]),
                "Content-Disposition": f'attachment; filename="{version}.{suffix}"',
                "Cache-Control": "private, no-store" if private else "no-store",
            },
        )

    @router.get("/datasets/{dataset}/versiones/{version}/diccionario")
    def dictionary(
        dataset: Dataset,
        version: UUID,
        filters: Annotated[MetadataFilters, Query()],
        access: Access,
    ):
        _, obj = repo.distribution(access, dataset, pin(filters, version), "dictionary")
        with verified_file(obj) as stream:
            return json.load(stream)

    @router.get("/datasets/{dataset}/versiones/{version}/metodologia")
    def methodology(
        dataset: Dataset,
        version: UUID,
        filters: Annotated[MetadataFilters, Query()],
        access: Access,
    ):
        _, obj = repo.distribution(access, dataset, pin(filters, version), "methodology")
        with verified_file(obj) as stream:
            return json.load(stream)

    if private:

        @router.get("/empresas/{expediente}/resumen-financiero", response_model=DataPage)
        def historical_company(
            expediente: Annotated[int, Path(ge=1)],
            periodo: Annotated[str, Query(pattern=r"^20(1[2-9]|2[0-6])$")],
            access: Access,
            response: Response,
            fuente: Literal["bi", "ranking"] = "bi",
            release_id: UUID | None = None,
        ):
            return get_page(
                "scvs.history." + fuente,
                Filters(periodo=periodo, release_id=release_id, limit=1),
                access,
                response,
                entity=expediente,
            )

    return router
