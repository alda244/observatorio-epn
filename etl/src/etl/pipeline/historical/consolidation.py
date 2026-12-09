"""Proposed Gold contracts and deterministic, provenance-preserving reconciliation.

These functions operate on typed candidates. They do not write Gold or touch SQL.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

import polars as pl

from etl import config
from etl.common import guardar_json, sha256_archivo
from etl.contracts.financial_history import BI_MONEY, RATIO_FORMULAS
from etl.pipeline.historical.financial_statements import CONCEPT_LABELS, VENTAS_PAIR
from etl.pipeline.historical.shared import write_parquet

VERSION = "proposed-2026-12-06"
BALANCE_MEASURES = frozenset(CONCEPT_LABELS) | frozenset(VENTAS_PAIR.values())
FLOW_MEASURES = frozenset(BI_MONEY) - {
    "activos",
    "patrimonio",
    "deuda_total",
    "deuda_total_c_plazo",
}
BI_DEFINITIONS = {
    "ingresos_ventas": "Ingresos por ventas publicados; no asumir ingresos ordinarios",
    "activos": "Total de activos publicado por BI",
    "patrimonio": "Patrimonio publicado por BI",
    "utilidad_an_imp": "Resultado antes de impuestos; verificar ámbito de operaciones",
    "impuesto_renta": "Impuesto a la renta publicado; causado/diferido no asumido",
    "ingresos_totales": "Ingresos totales publicados; no sustituir ventas",
    "utilidad_ejercicio": "Resultado del ejercicio, separado de utilidad neta",
    "utilidad_neta": "Resultado neto publicado; no asumir ámbito del balance",
    "gastos_financieros": "Gastos financieros publicados; no equivalente automático a intereses",
    "gastos_admin_ventas": "Gastos de administración y ventas publicados",
    "depreciaciones": "Depreciación publicada; evitar doble suma dentro de gastos",
    "amortizaciones": "Amortización publicada; evitar doble suma dentro de gastos",
    "costos_ventas_prod": "Costos de ventas y producción; equivalencia de ámbito pendiente",
    "deuda_total": "Deuda total reportada; no homologar automáticamente a pasivo",
    "deuda_total_c_plazo": "Deuda de corto plazo reportada; no homologar a pasivo corriente",
    "total_gastos": "Gastos totales publicados; distinto del alias GASTOS de balance",
}
BI_TARGETS = {
    "activos": ("activo", "statement_total"),
    "patrimonio": ("patrimonio", "statement_total"),
    "ingresos_ventas": ("ventas", "sales_revenue"),
    "ingresos_totales": ("ingresos_totales", "total_revenue_reported"),
    "utilidad_an_imp": ("utilidad_antes_impuestos", "summary_reported_pretax"),
    "utilidad_neta": ("utilidad_neta", "summary_net_result"),
    "utilidad_ejercicio": ("utilidad_ejercicio", "summary_exercise_result"),
    "impuesto_renta": ("impuesto_renta", "summary_reported_income_tax"),
    "costos_ventas_prod": ("costo_ventas_produccion", "summary_sales_production_cost"),
}


@dataclass(frozen=True)
class Candidate:
    expediente: int
    anio: int
    concept: str
    scope: str
    unit: str
    value: Decimal | None
    family: str
    edition: str | None
    observation_id: str
    status: str = "reported"
    quarantined: bool = False
    quality_flags: tuple[str, ...] = ()


def parse_exact(token: str | None, employment: bool = False) -> Decimal | None:
    if token is None or not token.strip():
        return None
    try:
        value = Decimal(token.strip().replace(",", "."))
    except InvalidOperation:
        return None
    if not value.is_finite() or (employment and (value < 0 or value != value.to_integral_value())):
        return None
    return value


def reconcile_candidates(candidates: list[Candidate], stock: bool) -> dict:
    if not candidates:
        return {"value": None, "status": "missing", "observation_ids": []}
    grain = {(c.expediente, c.anio, c.concept, c.scope, c.unit) for c in candidates}
    if len(grain) != 1:
        raise ValueError("No conciliar conceptos, ámbitos, unidades o claves diferentes")
    if any(
        not c.scope.strip()
        or not c.unit.strip()
        or not c.concept.strip()
        or c.family not in {"balance", "bi_original", "bi", "ranking"}
        for c in candidates
    ):
        raise ValueError("Se requiere definición y familia conocida")
    if any(c.expediente <= 0 or not 2012 <= c.anio <= 2025 for c in candidates):
        raise ValueError("Clave fuera del contrato de cohorte histórica")
    for candidate in candidates:
        if candidate.edition is not None:
            date.fromisoformat(candidate.edition)
    if any(
        c.value is not None and (not isinstance(c.value, Decimal) or not c.value.is_finite())
        for c in candidates
    ):
        raise ValueError("El contrato requiere Decimal finito, nunca float")
    # A newer missing observation is not permission to resurrect an older value.
    latest = {
        family: max(c.edition or "" for c in candidates if c.family == family)
        for family in {c.family for c in candidates}
    }
    available = [
        c
        for c in candidates
        if c.status in ("reported", "derived")
        and c.value is not None
        and not c.quarantined
        and (c.edition or "") == latest[c.family]
    ]
    priorities = (
        {"balance": 0, "bi_original": 2, "bi": 3, "ranking": 4}
        if stock
        else {"bi_original": 0, "bi": 1, "ranking": 2, "balance": 3}
    )
    ranked = sorted(
        available,
        key=lambda c: (
            priorities.get(c.family, 99)
            + (1 if stock and c.family == "balance" and c.status == "derived" else 0),
            c.observation_id,
        ),
    )
    ids = sorted(c.observation_id for c in candidates)
    if not ranked:
        return {"value": None, "status": "missing_or_ineligible", "observation_ids": ids}
    # Within-family contradictory rows are ambiguous, not arbitrarily tie-broken.
    best = ranked[0]
    peers = [c for c in ranked if c.family == best.family and c.status == best.status]
    if len({c.value for c in peers}) > 1:
        return {"value": None, "status": "ambiguous_source", "observation_ids": ids}
    with localcontext() as ctx:
        ctx.prec = 80
        tolerance = (
            Decimal("0.01")
            if best.unit == "USD_nominal"
            else Decimal("0")
            if best.unit == "reported_persons"
            else Decimal("1e-12")
        )
        disagreement = any(abs(c.value - best.value) > tolerance for c in ranked)
    flags = sorted(set(best.quality_flags))
    return {
        "value": best.value,
        "status": "source_discrepancy" if disagreement else best.status,
        "selected_observation_id": best.observation_id,
        "observation_ids": ids,
        "quality_flags": flags,
        "ratio_eligible": not disagreement and not flags,
        "rule_version": VERSION,
    }


def ratio(
    numerator: Decimal | None, denominator: Decimal | None, quality_ok: bool = True
) -> Decimal | None:
    if not quality_ok or numerator is None or denominator is None or denominator <= 0:
        return None
    if not numerator.is_finite() or not denominator.is_finite():
        return None
    with localcontext() as ctx:
        ctx.prec = 50
        return numerator / denominator


def annual_growth(
    current: Decimal | None, previous: Decimal | None, year: int, previous_year: int
) -> Decimal | None:
    if year - previous_year != 1:
        return None
    result = ratio(current, previous)
    return None if result is None else result - 1


INDICATORS = {
    "crecimiento_ventas": "ventas_t/ventas_t_1-1; ejercicios consecutivos y base>0",
    "crecimiento_activos": "activo_t/activo_t_1-1; ejercicios consecutivos y base>0",
    "crecimiento_empleo": "empleados_t/empleados_t_1-1; misma definición y base>0",
    "variacion_utilidad": "utilidad_t-utilidad_t_1; admite pérdidas, no porcentaje con base<=0",
    "margen_neto": "utilidad_neta/ingresos_ventas; mismo ámbito del resultado",
    "margen_bruto": "(ventas-costo_ventas)/ventas; requiere costos equivalentes",
    "roa_promedio": "utilidad_neta/((activo_t+activo_t_1)/2); ambos activos>0 y años consecutivos",
    "roe_promedio": "utilidad_neta/((patrimonio_t+patrimonio_t_1)/2); ambos patrimonios>0",
    "liquidez_corriente": "activo_corriente/pasivo_corriente",
    "prueba_acida": "(activo_corriente-inventarios)/pasivo_corriente",
    "capital_trabajo": "activo_corriente-pasivo_corriente; USD nominal",
    "endeudamiento_activos": "pasivo/activo; deuda financiera no equivale a pasivo",
    "endeudamiento_patrimonio": "pasivo/patrimonio; patrimonio>0",
    "autonomia_patrimonial": "patrimonio/activo; patrimonio negativo conserva significado",
    "peso_pasivo_corriente": "pasivo_corriente/pasivo",
    "rotacion_activos_promedio": "ingresos_ventas/((activo_t+activo_t_1)/2)",
    "ventas_por_empleado": "ventas/empleados; proxy comercial, no VAB ni FTE",
    "remuneracion_media": "gasto_personal/empleados; sin doble suma padre-hijo",
    "intensidad_gasto_financiero": "gastos_financieros/ingresos_ventas",
    "tasa_impositiva_efectiva": "impuesto_renta/UAI; mismo ámbito y UAI>0",
    "concentracion_hhi_cohorte": "suma(cuota_ventas^2); indicar cobertura",
}


def feature_coverage(recovery: Path) -> pl.DataFrame:
    """Annual availability of proposed inputs; no value selection or calculation."""
    from etl.pipeline.historical.audit import resolve_path

    manifest = json.loads((recovery / "resumen.json").read_text())
    records = []
    for item in manifest["sources"]:
        sid = item["source_id"]
        if "rechazados" in sid:
            continue
        scan = pl.scan_parquet(resolve_path(item["coverage"]))
        schema = scan.collect_schema()
        if "anio" not in schema:
            continue
        wanted = (
            BALANCE_MEASURES
            if "estados_financieros" in sid
            else BI_MONEY
            | set(RATIO_FORMULAS)
            | {
                "n_empleados",
                "empleados",
                "ventas",
                "activo",
                "ingreso_total",
                "utilidad_antes_impuesto",
                "ir_causado",
            }
        )
        fields = sorted(set(schema) & set(wanted))
        if not fields:
            continue
        counts = (
            scan.group_by("anio")
            .agg(
                pl.len().alias("observations"),
                *[
                    (pl.col(c) == state).sum().alias(f"{c}:{state}")
                    for c in fields
                    for state in range(8)
                ],
            )
            .collect()
        )
        for year in counts.to_dicts():
            for name in fields:
                records.append(
                    {
                        "source_id": sid,
                        "anio": year["anio"],
                        "variable": name,
                        "observations": year["observations"],
                        "available": sum(year[f"{name}:{s}"] for s in (1, 2, 3, 4)),
                        "zero": year[f"{name}:1"] + year[f"{name}:3"],
                        "missing": year[f"{name}:0"],
                        "ambiguous": year[f"{name}:5"],
                        "invalid": year[f"{name}:6"],
                        "no_catalog": year[f"{name}:7"],
                    }
                )
    return pl.DataFrame(records)


def plan_consolidation(recovery: Path, audit: Path, analysis: Path, destination: Path) -> dict:
    if any(
        destination.resolve().is_relative_to(p.resolve())
        for p in (recovery, audit, analysis, config.CRUDO, config.PLATA)
    ):
        raise ValueError("La propuesta no puede sustituir entradas ni informes previos")
    audit_summary = json.loads((audit / "resumen.json").read_text())
    analysis_summary = json.loads((analysis / "resumen.json").read_text())
    if audit_summary["errors"]:
        raise ValueError("Auditoría fallida; no preparar consolidación")
    if audit_summary["provenance"]["manifest_sha256"] != sha256_archivo(recovery / "resumen.json"):
        raise ValueError("Auditoría de otra recuperación")
    if analysis_summary["provenance"]["manifest_sha256"] != sha256_archivo(
        recovery / "resumen.json"
    ):
        raise ValueError("Análisis de otra recuperación")
    datasets = {
        "empresa": {"grain": ["expediente"], "role": "identidad y categoría de referencia 2025"},
        "empresa_anio": {
            "grain": ["expediente", "anio"],
            "role": "solo claves observadas; clasificación histórica observada",
            "expected_rows": audit_summary["panel"].get("unique_company_year_all_editions"),
        },
        "cobertura_empresa_anio": {
            "grain": ["expediente", "anio"],
            "role": "rejilla potencial separada; ausencia no constituye observación financiera",
            "expected_rows": audit_summary["panel"].get("theoretical_company_year"),
        },
        "observacion_fuente": {
            "grain": ["source_id", "source_edition", "source_record"],
            "role": "referencias a recuperación; no duplicar todas las columnas crudas",
        },
        "medida_observada": {
            "grain": ["observation_id", "variable", "ramo", "concept_scope"],
            "role": "formato largo, todas las cuentas; valor, token/localizador, unidad y estado",
        },
        "medida_conciliada": {
            "grain": ["expediente", "anio", "concept", "scope", "unit"],
            "role": "valor elegido, discrepancias y vínculo a todas las candidatas",
        },
        "indicador": {
            "grain": ["expediente", "anio", "indicator", "formula_version"],
            "role": "insumos/procedencia y motivo si no calculable",
        },
        "agregado_cohorte": {
            "grain": ["categoria_referencia", "anio", "variable", "scope"],
            "role": "denominador, cobertura y panel común; nunca economía nacional",
        },
        "reem_estadistica": {
            "grain": ["edition", "anio", "territorio", "actividad", "variable", "population"],
            "role": "población nacional anónima independiente; totales/subtotales separados",
        },
        "bce_serie": {
            "grain": ["edition", "series_id", "periodo", "price_basis", "unit"],
            "role": "serie macro; sin expediente, revisiones y encadenamiento separados",
        },
    }
    result = {
        "status": "awaiting_methodological_approval_no_gold_generation",
        "rule_version": VERSION,
        "panel": audit_summary["panel"],
        "datasets": datasets,
        "balance_measures": sorted(BALANCE_MEASURES | {"capital_suscrito_asignado"}),
        "bi_measures": sorted(BI_MONEY | {"n_empleados"}),
        "reported_ratios": sorted(RATIO_FORMULAS),
        "measure_definitions": [
            {
                "concept": concept,
                "unit": "USD_nominal",
                "source": "balance",
                "source_field": concept,
                "definition": " / ".join(sorted(CONCEPT_LABELS.get(concept, {concept}))),
                "availability": "catalog and ramo dependent; ambiguity never filled",
                "cross_source_scope": (
                    "statement_total"
                    if concept in {"activo", "pasivo", "patrimonio"}
                    else "requires explicit scope equivalence"
                ),
            }
            for concept in sorted(BALANCE_MEASURES)
        ]
        + [
            {
                "concept": field,
                "unit": "USD_nominal",
                "source": "bi_original_latest",
                "source_field": field,
                "definition": BI_DEFINITIONS[field],
                "canonical_target": BI_TARGETS.get(field, (field, f"bi_reported_{field}"))[0],
                "scope": BI_TARGETS.get(field, (field, f"bi_reported_{field}"))[1],
                "availability": "measured in variable profiles; null never replaced with zero",
            }
            for field in sorted(BI_MONEY)
        ]
        + [
            {
                "concept": "empleados",
                "unit": "reported_persons",
                "source": "bi_original_latest",
                "source_field": "n_empleados",
                "definition": "nonnegative integral original token; never payroll estimate or FTE",
            },
            {
                "concept": "capital_suscrito_asignado",
                "unit": "USD_nominal",
                "definition": "label CAPITAL SUSCRITO Y/O ASIGNADO; never global code 601",
                "source": "account_and_catalog_binding_required",
            },
        ],
        "indicators": INDICATORS,
        "account_policy": (
            "retain every account through source references and lazy views; "
            "materialize approved concepts only; never use code alone as semantic key"
        ),
        "priority_stocks": [
            "balance_reported",
            "balance_derived_complete",
            "bi_original",
            "bi",
            "ranking",
        ],
        "priority_flows": [
            "bi_original",
            "bi",
            "ranking",
            "balance_only_if_scope_equivalence_is_approved",
        ],
        "source_flags": {
            "ranking.ingreso_total": "ingreso_total_no_reportado makes candidate ineligible",
            "ranking.utilidad_neta": "utilidad_no_reportada makes candidate ineligible",
            "balance": "preserve balance_descuadrado; block affected derived ratios",
        },
        "indicator_default_scope": {
            "ventas": "sales_revenue",
            "utilidad_neta": "summary_net_result",
            "activo": "statement_total",
            "patrimonio": "statement_total",
            "employment": "reported_persons_not_FTE",
            "fallback": "never cross scopes without approved equivalence",
        },
        "prohibited_equivalences": [
            "deuda_total=pasivo",
            "capital_301=capital_suscrito_601",
            "ingresos_ordinarios=ventas",
            "gastos=total_gastos",
            "BCE_activity=TEC_without_bridge",
        ],
        "real_values": "pending approved deflator/base/unit/bridge; no chained-volume sum",
        "blocking_review": [
            "approve variable scopes and cross-source priorities",
            "retain source disagreements; no silent arithmetic balancing",
            "employment parse from recovered original; do not infer from payroll",
        ],
        "manifest_sha256": sha256_archivo(recovery / "resumen.json"),
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    coverage_path = destination.with_name("cobertura_conceptos_anio.parquet")
    write_parquet(
        feature_coverage(recovery),
        coverage_path,
        {"manifest_sha256": result["manifest_sha256"], "scope": "availability_not_gold"},
    )
    result["candidate_coverage_path"] = str(coverage_path)
    guardar_json(destination, result)
    return result
