"""Contratos históricos: separar reporte, validación y comparabilidad."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation, localcontext

from etl.contracts.values import Measure
from etl.fuentes.financial_schema import CUENTAS, TOLERANCIA_BALANCE
from etl.fuentes.ranking_schema import COLUMNAS_CRUDAS

VERSION = "1.0.0"
RATIO_FORMULAS = {
    "liquidez_corriente": "activo_corriente/pasivo_corriente",
    "prueba_acida": "(activo_corriente-inventarios)/pasivo_corriente",
    "end_activo": "pasivo_total/activo_total",
    "end_patrimonial": "pasivo_total/patrimonio",
    "end_activo_fijo": "patrimonio/activo_fijo",
    "end_corto_plazo": "pasivo_corriente/pasivo_total",
    "end_largo_plazo": "pasivo_no_corriente/pasivo_total",
    "cobertura_interes": "utilidad_operacional/gastos_financieros",
    "apalancamiento": "activo_total/patrimonio",
    "apalancamiento_financiero": "(UAI/patrimonio)/(UAII/activo_total)",
    "end_patrimonial_ct": "cuentas_documentos_pagar_corto_plazo/patrimonio",
    "end_patrimonial_nct": "cuentas_documentos_pagar_largo_plazo/patrimonio",
    "apalancamiento_c_l_plazo": "cuentas_documentos_pagar_corto_y_largo_plazo/patrimonio",
    "rot_cartera": "ventas/cuentas_documentos_cobrar",
    "rot_activo_fijo": "ventas/activo_fijo",
    "rot_ventas": "ventas/activo_total",
    "per_med_cobranza": "cuentas_documentos_cobrar*365/ventas",
    "per_med_pago": "cuentas_documentos_pagar*365/compras",
    "impac_gasto_a_v": "gastos_administracion_ventas/ventas",
    "impac_carga_finan": "gastos_financieros/ventas",
    "rent_neta_activo": "(utilidad_neta/ventas)*(ventas/activo_total)",
    "margen_bruto": "(ventas-costo_ventas)/ventas",
    "margen_operacional": "utilidad_operacional/ventas",
    "rent_neta_ventas": "utilidad_neta/ventas",
    "rent_ope_patrimonio": "utilidad_operacional/patrimonio",
    "rent_ope_activo": "utilidad_operacional/activo_total",
    "roe": "utilidad_neta/patrimonio",
    "roa": "utilidad_neta/activo_total",
    "fortaleza_patrimonial": "capital_social/patrimonio",
}
BI_MONEY = {
    "ingresos_ventas",
    "activos",
    "patrimonio",
    "utilidad_an_imp",
    "impuesto_renta",
    "ingresos_totales",
    "utilidad_ejercicio",
    "utilidad_neta",
    "gastos_financieros",
    "gastos_admin_ventas",
    "depreciaciones",
    "amortizaciones",
    "costos_ventas_prod",
    "deuda_total",
    "deuda_total_c_plazo",
    "total_gastos",
}
RANK_MONEY = {
    "activo",
    "patrimonio",
    "ventas",
    "utilidad_antes_impuesto",
    "utilidad_ejercicio",
    "utilidad_neta",
    "ir_causado",
    "ingreso_total",
}
NONNEGATIVE = {
    "activos",
    "activo",
    "ingresos_ventas",
    "ventas",
    "ingresos_totales",
    "ingreso_total",
    "n_empleados",
    "empleados",
    "CUENTA_1",
    "CUENTA_2",
}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def exact_difference(left, *right):
    # Decimal usa precisión global 28 por defecto; los contratos monetarios admiten 38.
    with localcontext() as context:
        context.prec = 80
        for value in right:
            left -= value
        return left


@dataclass(frozen=True)
class Field:
    source_field: str
    kind: str
    definition: str
    unit: str
    scale: int
    concept: str
    formula: str | None = None
    origin: str = "official_reported"
    sign: str = "as_reported_no_automatic_negation"
    comparable: str = "same_definition_and_edition_only"

    def __post_init__(self):
        if self.kind not in {"metadata", "amount", "ratio", "employment"}:
            raise ValueError("Tipo de variable no declarado")
        if any(
            not isinstance(v, str) or not v.strip()
            for v in (self.source_field, self.definition, self.unit, self.concept)
        ):
            raise ValueError("Variable sin identidad/definición/unidad")
        if type(self.scale) is not int or not 0 <= self.scale < 38:
            raise ValueError("Escala decimal no soportada")


def fields_for(family, headers, account_labels=None):
    if family not in {"ranking", "bi", "detailed", "sector"} or len(set(headers)) != len(headers):
        raise ValueError("Familia o encabezado inválido")
    result = []
    metadata = {
        "bi": {
            "anio",
            "expediente",
            "posicion_general",
            "cia_imvalores",
            "id_estado_financiero",
            "cod_segmento",
            "ciiu_n1",
            "ciiu_n6",
        },
        "ranking": set(COLUMNAS_CRUDAS) - RANK_MONEY - {"empleados"},
        "detailed": {
            "AÑO",
            "EXPEDIENTE",
            "RUC",
            "NOMBRE",
            "RAMA_ACTIVIDAD",
            "DESCRIPCION_RAMA",
            "CIIU",
        },
        "sector": {"anio", "ciiu_n1", "descripcion"},
    }
    for name in headers:
        kind, unit, scale = "metadata", "identifier_or_text", 0
        definition, concept = name, f"{family}.{name}"
        formula = RATIO_FORMULAS.get(name) if family in {"bi", "sector"} else None
        if formula:
            kind, unit, scale = (
                "ratio",
                "days" if name.startswith("per_med_") else "coefficient",
                12,
            )
        elif (family in {"bi", "sector"} and name in BI_MONEY) or (
            family == "ranking" and name in RANK_MONEY
        ):
            kind, unit, scale = "amount", "USD_nominal", 6
        elif family in {"bi", "ranking"} and name in {"empleados", "n_empleados"}:
            kind, unit, scale = "employment", "reported_persons", 0
        elif family == "detailed" and name.startswith("CUENTA_"):
            code = name.removeprefix("CUENTA_")
            if not account_labels or code not in account_labels:
                raise ValueError("Cuenta sin catálogo de la edición")
            kind, unit, scale = "amount", "USD_nominal", 6
            definition, concept = account_labels[code], "account." + code
            if code in CUENTAS:
                concept = CUENTAS[code]
        elif name not in metadata[family]:
            raise ValueError("Campo no declarado por la familia; versionar el contrato")
        result.append(Field(name, kind, definition, unit, scale, concept, formula))
    return tuple(result)


@dataclass(frozen=True)
class HistoricalContract:
    family: str
    edition: str
    source_sha256: str
    period_start: int
    period_end: int
    fields: tuple[Field, ...]
    catalog_sha256: str | None = None
    version: str = VERSION
    publication_eligible: bool = False

    def __post_init__(self):
        if self.family not in {"ranking", "bi", "detailed", "sector"}:
            raise ValueError("Familia no soportada")
        if not 2012 <= self.period_start <= self.period_end <= 2026:
            raise ValueError("Períodos inválidos")
        if not re.fullmatch(r"[0-9a-f]{64}", self.source_sha256) or not self.edition:
            raise ValueError("Edición y hash requeridos")
        if self.family == "detailed" and not self.catalog_sha256:
            raise ValueError("Catálogo de cuentas de la edición requerido")
        if self.catalog_sha256 is not None and not re.fullmatch(
            r"[0-9a-f]{64}", self.catalog_sha256
        ):
            raise ValueError("Hash de catálogo inválido")
        if not self.fields or len({f.source_field for f in self.fields}) != len(self.fields):
            raise ValueError("Esquema vacío o duplicado")
        if not any(f.kind != "metadata" for f in self.fields):
            raise ValueError("Recurso financiero sin medidas declaradas")
        required = {
            "bi": {"anio", "expediente", "activos", "patrimonio"},
            "ranking": {"anio", "expediente", "activo", "patrimonio"},
            "detailed": {"AÑO", "EXPEDIENTE", "CUENTA_1", "CUENTA_2", "CUENTA_3"},
            "sector": {"anio", "ciiu_n1"},
        }
        if not required[self.family] <= {f.source_field for f in self.fields}:
            raise ValueError("Faltan claves o totales mínimos de la familia")
        if self.publication_eligible or self.version != VERSION:
            raise ValueError("Estos contratos privados no autorizan publicación")

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        if set(data) != set(cls.__dataclass_fields__):
            raise ValueError("Contrato con campos faltantes o no declarados")
        try:
            return cls(**{**data, "fields": tuple(Field(**f) for f in data["fields"])})
        except TypeError as error:
            raise ValueError("Definición de variable inválida") from error

    @property
    def fingerprint(self):
        return hashlib.sha256(canonical(self.to_dict()).encode()).hexdigest()

    def validate_resource(self, sha256, headers, year):
        if sha256 != self.source_sha256 or tuple(headers) != tuple(
            f.source_field for f in self.fields
        ):
            raise ValueError("Recurso/esquema no pertenece a la edición")
        if type(year) is not int or not self.period_start <= year <= self.period_end:
            raise ValueError("Ejercicio no autorizado por la edición")


def parse_field(field, token, *, decimal_separator=".", status=None, evidence=None):
    """No convierte sentinelas desconocidos, coma de miles o vacíos en cero."""
    if field.kind == "metadata":
        raise ValueError("Identificadores no son medidas financieras")
    value = None
    if token is not None and str(token).strip():
        raw = str(token).strip()
        pattern = r"^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$"
        if isinstance(token, bool) or not re.fullmatch(pattern, raw):
            raise ValueError("Token numérico no declarado; conservar en cuarentena")
        other = "," if decimal_separator == "." else "."
        if other in raw or decimal_separator not in {".", ","}:
            raise ValueError("Separador distinto del contrato")
        try:
            value = Decimal(raw.replace(decimal_separator, "."))
        except InvalidOperation as exc:
            raise ValueError("Decimal inválido") from exc
        if field.kind == "employment" and value == value.to_integral_value():
            value = value.to_integral_value()
        if not value.is_finite() or value.as_tuple().exponent < -field.scale:
            raise ValueError("Precisión de origen excede el contrato; no redondear")
        if abs(value) >= Decimal(10) ** (38 - field.scale):
            raise ValueError("Desbordamiento NUMERIC del contrato")
    return Measure.parse(value, status=status, evidence=evidence)


def validate_record(contract, record, *, year, source_sha256):
    contract.validate_resource(source_sha256, record.keys(), year)
    if contract.family != "sector":
        key = record.get("expediente", record.get("EXPEDIENTE"))
        if not re.fullmatch(r"[1-9][0-9]*(?:\.0+)?", str(key)):
            raise ValueError("Expediente de la observación inválido")
    if contract.family in {"bi", "detailed", "sector"}:
        period = record.get("anio", record.get("AÑO"))
        if str(period) not in {str(year), str(year) + ".0"}:
            raise ValueError("Año de la fila no corresponde al recurso")
    measures, reasons = {}, []
    for field in contract.fields:
        if field.kind == "metadata":
            continue
        token = record[field.source_field]
        try:
            measure = parse_field(
                field, token, decimal_separator="," if contract.family == "detailed" else "."
            )
            reason = None
            decision = "accepted" if measure.value is not None else "missing"
            if field.kind == "ratio" and measure.value is not None:
                decision = "withheld" if measure.value == 0 else "reported_only"
                reason = (
                    "reported_zero_semantics_unverified"
                    if measure.value == 0
                    else "official_reported_separate_from_computed"
                )
            if (
                field.source_field in NONNEGATIVE
                and measure.value is not None
                and measure.value < 0
            ):
                decision, reason = "rejected", "negative_nonnegative_measure"
            measures[field.source_field] = (field, measure, decision, reason)
            if decision == "rejected":
                reasons.append(reason)
        except ValueError as error:
            measures[field.source_field] = (field, None, "rejected", str(error))
            reasons.append("invalid_token_or_precision:" + field.source_field)

    def val(name):
        item = measures.get(name)
        return item[1].value if item and item[1] is not None else None

    if contract.family in {"ranking", "bi"}:
        asset = "activo" if contract.family == "ranking" else "activos"
        if val(asset) is None or val("patrimonio") is None:
            reasons.append("missing_summary_balance_totals")
        sales, total = (
            ("ventas", "ingreso_total")
            if contract.family == "ranking"
            else ("ingresos_ventas", "ingresos_totales")
        )
        if (
            val(sales) is not None
            and val(total) is not None
            and exact_difference(val(sales), val(total)) > Decimal(str(TOLERANCIA_BALANCE))
        ):
            reasons.append("sales_exceed_reported_total_no_missing_imputation")
    if contract.family == "detailed":
        a, p, e = (val("CUENTA_" + code) for code in ("1", "2", "3"))
        if any(v is None for v in (a, p, e)):
            reasons.append("missing_balance_totals")
        elif abs(exact_difference(a, p, e)) > Decimal(str(TOLERANCIA_BALANCE)):
            reasons.append("balance_mismatch")
    return measures, sorted(set(reasons))
