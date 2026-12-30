from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

Group = Literal["TEC", "G", "C", "M", "K"]
Format = Literal["csv", "parquet", "dictionary", "methodology"]


class ScopeFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    periodo: str = Field(default="2025", pattern=r"^20(1[2-9]|2[0-6])$")
    poblacion: str = Field(default="cohort2025", pattern=r"^[A-Za-z0-9_.-]{1,64}$")


class Filters(ScopeFilters):
    release_id: UUID | None = None
    grupo: Group | None = None
    en_piloto: bool | None = None
    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=2048)


class MetadataFilters(ScopeFilters):
    release_id: UUID | None = None

    @property
    def grupo(self):
        return None

    @property
    def en_piloto(self):
        return None

    @property
    def cursor(self):
        return None

    @property
    def limit(self):
        return 50


class VersionFilters(ScopeFilters):
    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=2048)


class CatalogFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Measure(BaseModel):
    value: Decimal | None
    status: Literal["observed", "missing", "not_reported", "not_applicable"]
    unit: Literal["USD"] = "USD"


class Indicator(BaseModel):
    value: Decimal | None
    reason: (
        Literal["denominator_missing", "denominator_zero", "numerator_missing", "component_missing"]
        | None
    )
    unit: Literal["ratio", "USD"]


class Indicators(BaseModel):
    liquidity: Indicator
    working_capital: Indicator
    leverage: Indicator
    net_margin: Indicator


class FinancialRecord(BaseModel):
    expediente: int
    anio: int
    grupo: Group
    en_piloto: bool
    currency: Literal["USD"]
    cuentas: dict[str, Measure]
    indicadores: Indicators
    source_resource_id: UUID
    source_sha256: str
    edition_id: UUID
    execution_id: UUID


class IndicatorRecord(BaseModel):
    expediente: int
    anio: int
    grupo: Group
    indicadores: Indicators


class FinancialPage(BaseModel):
    release_id: UUID
    generation: int
    dataset_id: str
    periodo: str
    poblacion: str
    total: int
    limit: int
    next_cursor: str | None
    datos: list[FinancialRecord]


class IndicatorPage(FinancialPage):
    datos: list[IndicatorRecord]


class DataPage(FinancialPage):
    datos: list[dict[str, JsonValue]]


class Distribution(BaseModel):
    format: Format
    bytes: int
    sha256: str
    media_type: str


class Metadata(BaseModel):
    release_id: UUID
    dataset_id: str
    periodo: str
    poblacion: str
    kind: str
    rows: int
    generation: int
    quality_approved: bool
    publication_eligible: bool
    provenance: dict[str, JsonValue]
    distributions: list[Distribution]


def financial(raw):
    accounts = {
        n[:-7]: {"value": raw[n[:-7]], "status": v} for n, v in raw.items() if n.endswith("_status")
    }
    if not accounts:
        raise ValueError("Contrato financiero incompatible")
    indicators = {
        n: {
            "value": raw[n],
            "reason": raw[n + "_reason"],
            "unit": "USD" if n == "working_capital" else "ratio",
        }
        for n in ("liquidity", "working_capital", "leverage", "net_margin")
    }
    return FinancialRecord(
        expediente=raw["expediente"],
        anio=raw["anio"],
        grupo=raw["grupo"],
        en_piloto=raw["en_piloto"],
        currency=raw["currency"],
        cuentas=accounts,
        indicadores=indicators,
        source_resource_id=raw["resource_id"],
        source_sha256=raw["silver_sha256"],
        edition_id=raw["silver_edition_id"],
        execution_id=raw["source_execution_id"],
    )


class CatalogItem(BaseModel):
    product_id: str
    period: str
    population: str
    release_id: UUID
    record_count: int


class CatalogPage(BaseModel):
    datos: list[CatalogItem]


class VersionItem(BaseModel):
    release_id: UUID
    generation: int
    record_count: int


class VersionPage(BaseModel):
    total: int
    limit: int
    next_cursor: str | None
    datos: list[VersionItem]
