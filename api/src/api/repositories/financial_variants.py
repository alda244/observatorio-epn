"""Indicadores analíticos complementarios calculados por el ETL (`calcular-variantes-financieras`).

Se leen de los artefactos publicados en la raíz de datos y se indexan por expediente. No
sustituyen los indicadores oficiales del Gold activo: cada valor declara su estado,
fórmula y motivo."""

from __future__ import annotations

import csv
import json
from functools import lru_cache
from pathlib import Path

from api.config import financial_variants_dir

FILES = ("margen_bruto_alternativo", "patrimonio_derivado", "empleo_atipico")


@lru_cache(maxsize=4)
def _load(folder: str, stamp: tuple) -> dict:
    root = Path(folder)
    index: dict[str, dict[int, dict]] = {name: {} for name in FILES}
    for name in FILES:
        path = root / f"{name}.csv"
        if not path.is_file():
            continue
        with path.open(encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                index[name].setdefault(int(row["expediente"]), {})[int(row["anio"])] = row
    summary_path = root / "resumen.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    return {"index": index, "version": summary.get("version"), "summary": summary}


def variants() -> dict:
    """Artefactos vigentes; se recargan solo si cambia algún archivo."""
    root = financial_variants_dir()
    stamp = tuple(
        (name, (root / f"{name}.csv").stat().st_mtime_ns if (root / f"{name}.csv").is_file() else 0)
        for name in FILES
    )
    return _load(str(root), stamp)


def _number(value):
    return None if value in (None, "") else float(value)


def summary_statement_differences(figures: list[dict]) -> list[dict]:
    """Ejercicios en que el resumen y el estado financiero publican valores distintos."""
    pairs = {
        "utilidad_neta": ("summary_net_result", "statement_utilidad_neta"),
        "costo_ventas_produccion": (
            "summary_sales_production_cost",
            "statement_costo_ventas_produccion",
        ),
    }
    values: dict[tuple[int, str, str], float] = {}
    for row in figures:
        if row.get("status") == "reported" and row.get("valor") not in (None, ""):
            values[(row["anio"], row["concept"], row["scope"])] = float(row["valor"])
    result = []
    for (year, concept, scope), summary in sorted(values.items()):
        if concept not in pairs or scope != pairs[concept][0]:
            continue
        statement = values.get((year, concept, pairs[concept][1]))
        if statement is not None and abs(statement - summary) > 1:
            result.append(
                {
                    "anio": year,
                    "concepto": concept,
                    "resumen": summary,
                    "estado_financiero": statement,
                    "diferencia": statement - summary,
                    "estado": "inconsistente",
                }
            )
    return result


def analytic_indicators(company_id: int, figures: list[dict], official: list[dict]) -> dict:
    """Valores complementarios de una empresa con su estado frente al indicador oficial."""
    data = variants()
    index = data["index"]
    official_margin = {r["anio"]: r for r in official if r.get("indicator") == "margen_bruto"}
    margin = []
    for year, row in sorted(index["margen_bruto_alternativo"].get(company_id, {}).items()):
        current = official_margin.get(year, {})
        margin.append(
            {
                "anio": year,
                "oficial": _number(current.get("valor")),
                "estado_oficial": "oficial"
                if current.get("status") == "calculated"
                else "no_disponible",
                "valor": _number(row["margen_bruto_variante"]),
                "estado": "calculado",
                "motivo": row["motivo"],
                "costo_usado": row["costo_usado"],
                "formula": row["formula"],
            }
        )
    equity = [
        {
            "anio": year,
            "publicado": _number(row["patrimonio_publicado"]),
            "estado_publicado": "inconsistente",
            "valor": _number(row["patrimonio_derivado"]),
            "estado": "derivado",
            "evidencia": row["evidencia"],
            "formula": row["formula"],
        }
        for year, row in sorted(index["patrimonio_derivado"].get(company_id, {}).items())
    ]
    employment = [
        {
            "anio": year,
            "valor": _number(row["empleados"]),
            "estado": "inconsistente" if row["clase"] == "salto_aislado" else "cambio_de_nivel",
            "clase": row["clase"],
            "fuentes": row["fuentes"],
        }
        for year, row in sorted(index["empleo_atipico"].get(company_id, {}).items())
    ]
    return {
        "version": data["version"],
        "nota": (
            "Indicadores analíticos complementarios; no reemplazan los indicadores oficiales del "
            "Gold activo ni modifican sus fórmulas."
        ),
        "margen_bruto_alternativo": margin,
        "patrimonio_derivado": equity,
        "empleo_atipico": employment,
        "diferencias_resumen_estado": summary_statement_differences(figures),
    }
