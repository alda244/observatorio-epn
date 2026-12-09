"""Private Gold DTOs preserve Decimal and original provenance fields."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class GoldIndicator(BaseModel):
    indicator: str
    formula_version: str
    unit: str
    value: Decimal | None
    value_exact: str | None
    status: Literal["calculated", "unavailable"]
    reason: str | None
    operand_ids: list[str]
    artifact_path: str
    artifact_row: int


class GoldPage(BaseModel):
    fingerprint: str
    expediente: int
    anio: int
    datos: list[GoldIndicator]


class GoldDatasetPage(BaseModel):
    model_config = ConfigDict(ser_json_inf_nan="strings")

    fingerprint: str
    dataset: str
    total: int
    limit: int
    next_cursor: str | None
    datos: list[dict[str, Any]]


class GoldDatasetFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)


class CohortAggregate(BaseModel):
    categoria_referencia: str
    cohort_companies: int
    panel_companies: int
    observed_company_years: int
    reported_values: int
    eligible_values: int
    sum_reported: Decimal | None
    sum_reported_exact: str | None
    sum_eligible: Decimal | None
    sum_eligible_exact: str | None
    coverage_cohort: Decimal | None
    coverage_observed: Decimal | None
    coverage_panel: Decimal | None
    artifact_path: str
    artifact_row: int


class CohortAnalysis(BaseModel):
    fingerprint: str
    anio: int
    concept: str
    scope: str
    unit: str
    panel: str
    datos: list[CohortAggregate]
