"""RUC desde el directorio reorganizado y persistencia Decimal del ranking."""

from decimal import Decimal

import pandas as pd
import polars as pl
import pytest

from etl.pipeline.historical import rankings as rk


@pytest.fixture
def directorio(tmp_path, monkeypatch):
    atributos = tmp_path / "atributos" / "2025"
    atributos.mkdir(parents=True)
    pd.DataFrame({"expediente": [10, 20], "ruc": ["1790000000001", "no-es-ruc"]}).to_csv(
        atributos / "bi_compania_2026-12-05.csv", index=False
    )
    monkeypatch.setattr(rk, "CRUDO_SCVS", tmp_path)
    return tmp_path


def test_agregar_ruc_usa_la_edicion_vigente_del_directorio_reorganizado(directorio):
    df = pd.DataFrame({"expediente": [10, 20, 30]})
    resultado = rk.agregar_ruc(df)
    assert resultado.loc[resultado["expediente"] == 10, "ruc"].iloc[0] == "1790000000001"
    assert pd.isna(resultado.loc[resultado["expediente"] == 20, "ruc"].iloc[0])
    assert not resultado.loc[resultado["expediente"] == 20, "ruc_valido"].iloc[0]
    assert pd.isna(resultado.loc[resultado["expediente"] == 30, "ruc_original"].iloc[0])


def test_agregar_ruc_sin_directorio_no_falla(tmp_path, monkeypatch):
    monkeypatch.setattr(rk, "CRUDO_SCVS", tmp_path)
    df = pd.DataFrame({"expediente": [1]})
    resultado = rk.agregar_ruc(df)
    assert pd.isna(resultado["ruc"].iloc[0])


def test_to_decimal_parquet_castea_dinero_sin_perder_tipo():
    plata = pd.DataFrame({"activo": [1000.5], "empleados": [3], "nombre": ["X"]})
    frame = rk._to_decimal_parquet(plata)
    assert frame.schema["activo"] == pl.Decimal(38, 6)
    assert frame["activo"][0] == Decimal("1000.500000")
    assert frame.schema["empleados"] == pl.Int64
