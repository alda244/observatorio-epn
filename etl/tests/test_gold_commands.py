"""Moving command composition must preserve existing operator entrypoints."""

from typer.testing import CliRunner

from etl.cli import app


def test_historical_gold_commands_remain_available_without_database():
    result = CliRunner().invoke(app, ["historico", "--help"])
    assert result.exit_code == 0
    for command in [
        "cargar-gold",
        "verificar-postgres-gold",
        "construir-vistas-gold",
        "activar-gold",
        "preparar-retiro-modelo",
        "verificar-modelo",
        "recuperar-cohorte",
    ]:
        assert command in result.output
    assert "habilitar-lectura-gold" not in result.output
