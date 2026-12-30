"""Estados financieros: la identidad del balance."""

import pandas as pd
import pandera.errors as pe
import pytest

from etl.fuentes import financial_schema as financials


def balance(expediente: int, activo=1000.0, pasivo=400.0, patrimonio=600.0, **extra) -> dict:
    base = {
        "expediente": expediente,
        "anio": 2025,
        "nombre": f"EMPRESA {expediente} S.A.",
        "ruc": "1790000000001",
        "activo": activo,
        "pasivo": pasivo,
        "patrimonio": patrimonio,
        "gasto_personal": 100.0,
    }
    return base | extra


def test_el_activo_es_igual_al_pasivo_mas_el_patrimonio():
    df = pd.DataFrame([balance(1), balance(2, activo=2000.0, pasivo=500.0, patrimonio=1500.0)])
    assert financials.ESQUEMA.validate(df, lazy=True) is not None


def test_un_balance_descuadrado_no_pasa_la_validacion():
    df = pd.DataFrame([balance(1, activo=1000.0, pasivo=400.0, patrimonio=100.0)])
    with pytest.raises(pe.SchemaErrors):
        financials.ESQUEMA.validate(df, lazy=True)


def test_la_tolerancia_absorbe_el_redondeo_pero_no_un_error():
    apenas = pd.DataFrame([balance(1, activo=1000.5, pasivo=400.0, patrimonio=600.0)])
    assert financials.ESQUEMA.validate(apenas, lazy=True) is not None
    df = pd.DataFrame([balance(1, activo=1002.0, pasivo=400.0, patrimonio=600.0)])
    with pytest.raises(pe.SchemaErrors):
        financials.ESQUEMA.validate(df, lazy=True)


def test_el_gasto_en_personal_suma_las_cuentas_de_nomina():
    assert "sueldos_salarios_remuneraciones" in financials.CUENTAS_PERSONAL
    assert len(financials.CUENTAS_PERSONAL) == 5
    assert all(c in financials.CUENTAS.values() for c in financials.CUENTAS_PERSONAL)
