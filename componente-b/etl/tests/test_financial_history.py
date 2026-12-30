"""Contratos por familia/edición y ensayo histórico sin acceso a fuentes externas."""

from dataclasses import replace
from decimal import Decimal

import pytest

from etl.contracts.financial_history import (
    HistoricalContract,
    fields_for,
    parse_field,
    validate_record,
)


def make_contract(family="bi", headers=None, year=2017, sha="a" * 64):
    headers = headers or [
        "anio",
        "expediente",
        "activos",
        "patrimonio",
        "ingresos_ventas",
        "ingresos_totales",
        "n_empleados",
        "apalancamiento",
    ]
    return HistoricalContract(
        family, "fixture-" + str(year), sha, year, year, fields_for(family, headers)
    )


def record():
    return {
        "anio": "2017",
        "expediente": "1",
        "activos": "100.00",
        "patrimonio": "-20.00",
        "ingresos_ventas": "0",
        "ingresos_totales": "0",
        "n_empleados": "0",
        "apalancamiento": "0",
    }


def test_cero_nulo_y_ratio_reportado_no_se_confunden():
    contract = make_contract()
    measures, reasons = validate_record(contract, record(), year=2017, source_sha256="a" * 64)
    assert not reasons and measures["ingresos_ventas"][1].value == Decimal(0)
    assert measures["n_empleados"][1].status == "observed"
    assert measures["apalancamiento"][1].value == 0 and measures["apalancamiento"][2] == "withheld"
    null = {**record(), "ingresos_totales": None}
    parsed, _ = validate_record(contract, null, year=2017, source_sha256="a" * 64)
    assert parsed["ingresos_totales"][1].status == "missing"
    field = contract.fields[2]
    with pytest.raises(ValueError):
        parse_field(field, None, status="not_reported")
    assert (
        parse_field(
            field, None, status="not_applicable", evidence="official-edition-field-note"
        ).status
        == "not_applicable"
    )
    with pytest.raises(ValueError):
        parse_field(field, "0", status="missing")


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-9999x", "1,234.56", "1.0000001", True])
def test_tokens_no_declarados_no_son_ceros(token):
    with pytest.raises(ValueError):
        parse_field(make_contract().fields[2], token)


def test_622_cuentas_extensibles_sin_inventar_catalogos_anteriores():
    labels = {"1": "ACTIVO", "2": "PASIVO", "3": "PATRIMONIO", "999": "CUENTA ADICIONAL FIXTURE"}
    headers = ["AÑO", "EXPEDIENTE", "CUENTA_1", "CUENTA_2", "CUENTA_3", "CUENTA_999"]
    fields = fields_for("detailed", headers, labels)
    with pytest.raises(ValueError):
        HistoricalContract("detailed", "fixture", "b" * 64, 2025, 2025, fields)
    c = HistoricalContract("detailed", "fixture", "b" * 64, 2025, 2025, fields, "c" * 64)
    data = dict(zip(headers, ["2025", "1", "100", "120", "-20", ",5"], strict=True))
    values, reasons = validate_record(c, data, year=2025, source_sha256="b" * 64)
    assert not reasons and values["CUENTA_999"][1].value == Decimal(".5")
    with pytest.raises(ValueError):
        validate_record(c, data, year=2024, source_sha256="b" * 64)
    _, bad = validate_record(c, {**data, "CUENTA_2": "1"}, year=2025, source_sha256="b" * 64)
    assert "balance_mismatch" in bad


def test_fuente_edicion_campos_y_granularidad():
    c = make_contract()
    for row, year, sha in [
        ({**record(), "extra": "1"}, 2017, "a" * 64),
        (record(), 2018, "a" * 64),
        (record(), 2017, "d" * 64),
        ({**record(), "anio": "2016"}, 2017, "a" * 64),
    ]:
        with pytest.raises(ValueError):
            validate_record(c, row, year=year, source_sha256=sha)
    with pytest.raises(ValueError):
        fields_for("bi", ["anio", "nuevo_numero_no_documentado"])
    with pytest.raises(ValueError):
        replace(c, publication_eligible=True)
    row = {**record(), "activos": "-1", "ingresos_ventas": "10"}
    _, reasons = validate_record(c, row, year=2017, source_sha256="a" * 64)
    assert "negative_nonnegative_measure" in reasons
    assert "sales_exceed_reported_total_no_missing_imputation" in reasons


def test_contrato_serializable_estricto():
    import json

    c = make_contract()
    restored = HistoricalContract.from_dict(json.loads(json.dumps(c.to_dict())))
    assert restored.fingerprint == c.fingerprint
    with pytest.raises(ValueError):
        HistoricalContract.from_dict({**c.to_dict(), "extra": True})
    with pytest.raises(ValueError):
        HistoricalContract.from_dict({**c.to_dict(), "version": "2.0.0"})


def test_aritmetica_de_38_digitos_no_usa_precision_global_28():
    c = make_contract()
    row = {
        **record(),
        "ingresos_ventas": "1000000000000000000000000000000.5",
        "ingresos_totales": "1000000000000000000000000000000",
    }
    _, reasons = validate_record(c, row, year=2017, source_sha256="a" * 64)
    assert "sales_exceed_reported_total_no_missing_imputation" not in reasons
    fields = fields_for(
        "detailed",
        ["AÑO", "EXPEDIENTE", "CUENTA_1", "CUENTA_2", "CUENTA_3"],
        {"1": "ACTIVO", "2": "PASIVO", "3": "PATRIMONIO"},
    )
    detailed = HistoricalContract("detailed", "fixture", "b" * 64, 2025, 2025, fields, "c" * 64)
    values = dict(
        zip(
            [f.source_field for f in fields],
            [
                "2025",
                "1",
                "1000000000000000000000000000003",
                "1",
                "1000000000000000000000000000000",
            ],
            strict=True,
        )
    )
    _, reasons = validate_record(detailed, values, year=2025, source_sha256="b" * 64)
    assert "balance_mismatch" in reasons
