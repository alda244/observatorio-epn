"""Agregado nacional de contratación pública desde los paquetes OCDS tabulares del SERCOP.

Independiente de la cohorte SCVS: cuenta todos los procesos de cada paquete anual. Reglas:
- Versiones: de cada proceso (`ocid`) se usa solo la versión (release) más reciente por fecha
  y, a igual fecha, por identificador; las demás se cuentan como versiones históricas.
- Adjudicaciones y contratos se cuentan por separado; un contrato no implica adjudicación del
  mismo año ni al revés. Montos solo en USD (valor corregido de la adjudicación si existe).
- Una adjudicación con varios proveedores se cuenta una vez y se informa como multiproveedor;
  los proveedores distintos se identifican por el RUC del identificador OCDS (`EC-RUC-…`).
- El año es el del paquete OCDS publicado por el SERCOP.
- Un contrato cuyo monto supera `ATYPICAL_RATIO` veces el de su adjudicación se marca como
  atípico (en 2024 diez contratos suman el 95,7 % del monto contratado publicado, p. ej. 43.024
  millones frente a una adjudicación de 325.941 USD). Se informan el monto publicado y el monto
  sin atípicos; los datos de origen no se modifican.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from etl.fuentes.registro_empresarial import LICENSE, _csv_rows

RUC = re.compile(r"EC-RUC-(\d{13})")
ATYPICAL_RATIO = 10
DECIMAL_TOLERANCE = Decimal("0.005")  # razón a menos de 0,5 % de una potencia de diez


def atypical_diagnosis(cases: list[tuple[str, Decimal, Decimal, Decimal | None]]) -> dict:
    """Describe los contratos atípicos sin corregirlos: cuántos tienen una razón contrato /
    adjudicación cercana a una potencia de diez (compatible con un separador decimal perdido) o
    exactamente entera (compatible con multiplicar por una cantidad o un plazo); ambas son
    hipótesis no comprobadas. También cuáles concentran el monto."""
    near_power = 0
    for _, award, amount, _ in cases:
        ratio = amount / award
        power = Decimal(10) ** len(str(int(ratio.to_integral_value()))) / 10
        for candidate in (power, power * 10):
            if abs(ratio / candidate - 1) <= DECIMAL_TOLERANCE:
                near_power += 1
                break
    integer = sum(1 for _, award, amount, _ in cases if (amount / award) % 1 == 0)
    ordered = sorted(cases, key=lambda c: c[2], reverse=True)
    total = sum((c[2] for c in cases), Decimal(0))
    return {
        "contratos": len(cases),
        "monto_usd": str(total),
        "razon_cercana_a_potencia_de_diez": near_power,
        "razon_entera": integer,  # contrato = adjudicación × un entero exacto
        "mayor_monto_sobre_valor_referencial": sum(
            1 for _, _, amount, tender in cases if tender and amount > tender * ATYPICAL_RATIO
        ),
        "principales": [
            {
                "ocid": ocid,
                "adjudicado_usd": str(award),
                "contratado_usd": str(amount),
                "valor_referencial_usd": str(tender) if tender is not None else None,
                "razon": str((amount / award).quantize(Decimal("0.01"))),
            }
            for ocid, award, amount, tender in ordered[:5]
        ],  # fmt: skip
    }


def _usd(amount: str | None, currency: str | None) -> Decimal | None:
    if not amount or currency != "USD":
        return None
    return Decimal(amount)


def package_aggregate(path: Path) -> dict:
    """Totales por método de contratación y categoría para un paquete anual."""
    year = int(path.stem.removeprefix("releases_"))
    with ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if n.startswith("metadata_"))
        metadata = next(csv.DictReader(io.TextIOWrapper(archive.open(name), encoding="utf-8-sig")))
        if metadata.get("License") != LICENSE or metadata.get("Version") != "1.1":
            raise ValueError(f"{path.name}: revisar licencia o versión OCDS")
        latest: dict[str, tuple[str, str]] = {}
        versions = 0
        for row in _csv_rows(archive, "releases", year):
            versions += 1
            candidate = (row.get("date") or "", row["id"])
            if candidate > latest.get(row["ocid"], ("", "")):
                latest[row["ocid"]] = candidate
        current = {(ocid, release) for ocid, (_, release) in latest.items()}
        tenders = {}
        for row in _csv_rows(archive, "tender", year):
            if (row["ocid"], row["release_id"]) in current:
                tenders[row["ocid"]] = (
                    row.get("procurementMethod") or "no_informado",
                    row.get("mainProcurementCategory") or "no_informada",
                    _usd(row.get("value_amount"), row.get("value_currency")),
                )
        suppliers: dict[tuple, set[str]] = defaultdict(set)
        for row in _csv_rows(archive, "suppliers", year):
            if (row["ocid"], row["release_id"]) in current:
                match = RUC.match(row["id"])
                suppliers[(row["ocid"], row["award_id"])].add(match[1] if match else row["id"])
        groups: dict[tuple, dict] = {}

        def group(ocid):
            method, category, _ = tenders.get(ocid, ("sin_licitacion", "no_informada", None))
            return groups.setdefault((method, category), {
                "procesos": 0, "valor_referencial_usd": Decimal(0), "adjudicaciones": 0,
                "adjudicaciones_activas": 0, "adjudicaciones_con_monto": 0,
                "monto_adjudicado_usd": Decimal(0), "adjudicaciones_multiproveedor": 0,
                "proveedores": set(), "contratos": 0, "contratos_con_monto": 0,
                "monto_contratado_usd": Decimal(0), "contratos_atipicos": 0,
                "monto_contratado_atipico_usd": Decimal(0),
            })  # fmt: skip

        for ocid in latest:
            entry = group(ocid)
            entry["procesos"] += 1
            value = tenders.get(ocid, (None, None, None))[2]
            entry["valor_referencial_usd"] += value or 0
        award_amounts: dict[tuple, Decimal] = {}
        atypical: list[tuple[str, Decimal, Decimal, Decimal | None]] = []
        for row in _csv_rows(archive, "awards", year):
            if (row["ocid"], row["release_id"]) not in current:
                continue
            entry = group(row["ocid"])
            entry["adjudicaciones"] += 1
            entry["adjudicaciones_activas"] += row.get("status") == "active"
            amount = _usd(
                row.get("correctedValue_amount") or row.get("amount"),
                row.get("correctedValue_currency") or row.get("currency"),
            )
            if amount is not None:
                entry["adjudicaciones_con_monto"] += 1
                entry["monto_adjudicado_usd"] += amount
                award_amounts[(row["ocid"], row["id"])] = amount
            providers = suppliers.get((row["ocid"], row["id"]), set())
            entry["adjudicaciones_multiproveedor"] += len(providers) > 1
            entry["proveedores"] |= providers
        for row in _csv_rows(archive, "contracts", year):
            if (row["ocid"], row["release_id"]) not in current:
                continue
            entry = group(row["ocid"])
            entry["contratos"] += 1
            amount = _usd(row.get("amount"), row.get("currency"))
            if amount is not None:
                entry["contratos_con_monto"] += 1
                entry["monto_contratado_usd"] += amount
                award = award_amounts.get((row["ocid"], row.get("awardID")))
                if award and amount > award * ATYPICAL_RATIO:
                    entry["contratos_atipicos"] += 1
                    entry["monto_contratado_atipico_usd"] += amount
                    tender = tenders.get(row["ocid"], (None, None, None))[2]
                    atypical.append((row["ocid"], award, amount, tender))
    all_providers = set().union(*(g["proveedores"] for g in groups.values())) if groups else set()
    rows = []
    for (method, category), values in sorted(groups.items()):
        rows.append({
            "anio": year, "metodo": method, "categoria": category,
            **{k: (str(v) if isinstance(v, Decimal) else len(v) if isinstance(v, set) else v)
               for k, v in values.items()},
        })  # fmt: skip
    return {
        "anio": year,
        "archivo": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "publicado_sercop": metadata.get("PublishedDate"),
        "licencia": metadata.get("License"),
        "politica_publicacion": metadata.get("PublicationPolicy"),
        "versiones_ocds": versions,
        "procesos": len(latest),
        "versiones_historicas_descartadas": versions - len(latest),
        "proveedores_distintos": len(all_providers),
        "diagnostico_atipicos": atypical_diagnosis(atypical),
        "filas": rows,
    }
