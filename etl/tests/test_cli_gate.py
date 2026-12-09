"""La CLI no carga cuando una etapa o la verificación rechaza los datos."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from typer.testing import CliRunner

from etl.cli import app
from etl.pipeline import (
    consolidate,
    financials,
    load,
    profile,
    ranking,
    universe,
    urls,
    verify,
    web,
)

runner = CliRunner()


@pytest.fixture
def pipeline(monkeypatch):
    etapas = {}
    for modulo in (ranking, financials, universe, urls, web, profile, consolidate, verify, load):
        funcion = AsyncMock() if modulo in (urls, web) else Mock()
        monkeypatch.setattr(modulo, "ejecutar", funcion)
        etapas[modulo.__name__.rsplit(".", 1)[-1]] = funcion
    etapas["verify"].return_value = SimpleNamespace(fallas=[], avisos=[])
    return etapas


@pytest.mark.parametrize("comando", [["todo", "--con-bd"], ["bd"]])
def test_fallas_impiden_cargar_y_devuelven_salida_no_cero(pipeline, comando):
    pipeline["verify"].return_value = SimpleNamespace(fallas=["balance inválido"], avisos=[])
    resultado = runner.invoke(app, comando)
    assert resultado.exit_code == 1
    pipeline["load"].assert_not_called()


@pytest.mark.parametrize(
    "etapa",
    ["ranking", "financials", "universe", "urls", "web", "profile", "consolidate", "verify"],
)
def test_excepcion_de_etapa_impide_cargar(pipeline, etapa):
    pipeline[etapa].side_effect = RuntimeError("fallo de etapa")
    resultado = runner.invoke(app, ["todo", "--con-bd"])
    assert resultado.exit_code != 0
    assert isinstance(resultado.exception, RuntimeError)
    pipeline["load"].assert_not_called()


@pytest.mark.parametrize("comando", [["todo", "--con-bd"], ["bd"]])
def test_validacion_exitosa_carga_una_vez_despues_de_verificar(pipeline, comando):
    orden = []
    pipeline["verify"].side_effect = lambda *a: (
        orden.append("verificar") or SimpleNamespace(fallas=[])
    )
    pipeline["load"].side_effect = lambda *a, **kw: orden.append("cargar")
    resultado = runner.invoke(app, comando)
    assert resultado.exit_code == 0, resultado.output
    assert orden == ["verificar", "cargar"]
    pipeline["load"].assert_called_once()


def test_sin_con_bd_verifica_pero_no_carga(pipeline):
    resultado = runner.invoke(app, ["todo", "--anio", "2025", "--limite", "1"])
    assert resultado.exit_code == 0
    pipeline["verify"].assert_called_once_with(2025)
    pipeline["load"].assert_not_called()


def test_avisos_sin_fallas_no_bloquean(pipeline):
    pipeline["verify"].return_value = SimpleNamespace(fallas=[], avisos=["cobertura parcial"])
    assert runner.invoke(app, ["todo", "--con-bd"]).exit_code == 0
    pipeline["load"].assert_called_once_with(2025)


def test_financieros_ausentes_impiden_la_carga_solicitada(pipeline):
    pipeline["financials"].side_effect = FileNotFoundError("sin balances del año")
    resultado = runner.invoke(app, ["todo", "--con-bd"])
    assert resultado.exit_code != 0
    assert isinstance(resultado.exception, FileNotFoundError)
    pipeline["verify"].assert_not_called()
    pipeline["load"].assert_not_called()


def test_bd_propaga_excepcion_del_verificador_sin_cargar(pipeline):
    pipeline["verify"].side_effect = OSError("manifiesto ilegible")
    assert runner.invoke(app, ["bd"]).exit_code != 0
    pipeline["load"].assert_not_called()


def test_bd_rechaza_seed_antes_de_tocar_datos(pipeline):
    resultado = runner.invoke(app, ["bd", "--seed"])
    assert resultado.exit_code != 0
    pipeline["load"].assert_not_called()


def test_verificar_independiente_conserva_salida_de_fallo(pipeline):
    pipeline["verify"].return_value = SimpleNamespace(fallas=["fallo"])
    assert runner.invoke(app, ["verificar", "--anio", "2025"]).exit_code == 1
    pipeline["load"].assert_not_called()


@pytest.mark.parametrize(
    ("caso", "valido"),
    [
        ("valido", True),
        ("cero_observado", True),
        ("patrimonio_negativo", True),
        ("limite_tolerancia", True),
        ("descuadrado", False),
        ("activo_negativo", False),
        ("activo_ausente", False),
    ],
)
def test_fixture_financiero_real_controla_la_carga(pipeline, caso, valido):
    from pathlib import Path

    import pandas as pd
    from pandera.errors import SchemaErrors

    datos = pd.read_csv(Path(__file__).parent / "fixtures/balances_gate.csv", dtype={"ruc": str})
    balance = datos.loc[datos["caso"].eq(caso)].drop(columns="caso")
    pipeline["financials"].side_effect = lambda *a: financials.ESQUEMA.validate(balance, lazy=True)
    resultado = runner.invoke(app, ["todo", "--con-bd"])
    if valido:
        assert resultado.exit_code == 0, resultado.output
        pipeline["load"].assert_called_once_with(2025)
    else:
        assert resultado.exit_code != 0
        assert isinstance(resultado.exception, SchemaErrors)
        pipeline["verify"].assert_not_called()
        pipeline["load"].assert_not_called()


def test_bd_conserva_anio_y_url_tras_validar(pipeline):
    resultado = runner.invoke(app, ["bd", "--anio", "2025", "--url", "postgresql://fixture"])
    assert resultado.exit_code == 0
    pipeline["verify"].assert_called_once_with(2025)
    pipeline["load"].assert_called_once_with(2025, "postgresql://fixture")


def test_sin_con_bd_tambien_reporta_fallas(pipeline):
    pipeline["verify"].return_value = SimpleNamespace(fallas=["fallo"])
    assert runner.invoke(app, ["todo"]).exit_code == 1
    pipeline["load"].assert_not_called()


@pytest.mark.parametrize("comando", [["todo", "--con-bd"], ["bd"]])
def test_resultado_de_verificacion_ausente_no_autoriza_carga(pipeline, comando):
    pipeline["verify"].return_value = None
    assert runner.invoke(app, comando).exit_code != 0
    pipeline["load"].assert_not_called()


def test_sin_carga_financieros_ausentes_conservan_la_omision_opcional(pipeline):
    pipeline["financials"].side_effect = FileNotFoundError("sin balances del año")
    assert runner.invoke(app, ["todo"]).exit_code == 0
    pipeline["verify"].assert_called_once_with(2025)
    pipeline["load"].assert_not_called()
