"""Pruebas de publicación SQL. Los datos de integración se revierten al terminar."""

import os
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine, text

from etl.publicacion.vistas import PRUEBAS_GOLD, _sql, construir_gold, construir_pib, vistas_gold


def test_consultas_sql_incluidas():
    assert len(vistas_gold()) == 21
    for nombre in (*PRUEBAS_GOLD, "bce_cobertura"):
        assert "select" in _sql("validar_" + nombre).lower()


@pytest.fixture
def conexion():
    if not os.getenv("TEST_DATABASE_URL"):
        pytest.skip("Requiere PostgreSQL de integración")
    engine = create_engine(os.environ["TEST_DATABASE_URL"])
    with engine.connect() as c, c.begin() as tx:
        yield c
        tx.rollback()
    engine.dispose()


class Sesion:
    """Cada operación usa un SAVEPOINT dentro del rollback de prueba."""

    def __init__(self, c):
        self.c = c

    @contextmanager
    def begin(self):
        with self.c.begin_nested():
            yield self.c


def version(c, filas=0):
    identificador = "e" * 64
    c.execute(
        text("""
        INSERT INTO public.gold_release
        (release_id,manifest_sha256,rule_version,manifest,integration_state)
        VALUES (:id,:id,'fixture',jsonb_build_object('observed_company_years',cast(:n as int),
        'quality', jsonb_build_object('indicator_status',jsonb_build_object(
        'calculated',0,'unavailable',0))), 'loading')
        """),
        {"id": identificador, "n": filas},
    )
    return identificador


def test_vistas_solo_para_version_validada(conexion):
    motor = Sesion(conexion)
    identificador = version(conexion)
    with pytest.raises(ValueError, match="validada"):
        construir_gold(motor, identificador)
    conexion.execute(
        text("UPDATE public.gold_release SET integration_state='validated' WHERE release_id=:id"),
        {"id": identificador},
    )
    for _ in range(2):
        resultado = construir_gold(motor, identificador)
        assert resultado["tests"] == 3
    assert construir_gold(motor, identificador, solo_vistas=True)["tests"] == 0
    for nombre in (*vistas_gold(), "sercop_adjudicacion_anual_entidad", "sri_empresa_resumen"):
        conexion.exec_driver_sql(f"SELECT * FROM public.v_{nombre} LIMIT 0")
    assert (
        conexion.scalar(
            text("SELECT count(*) FROM public.v_gold_release WHERE release_id=:id"),
            {"id": identificador},
        )
        == 1
    )


def test_fallo_de_conteo_revierte_ddl(conexion):
    identificador = version(conexion, 1)
    conexion.execute(
        text("UPDATE public.gold_release SET integration_state='validated' WHERE release_id=:id"),
        {"id": identificador},
    )
    conexion.exec_driver_sql("ALTER VIEW public.v_gold_indicador RENAME TO v_antes")
    with pytest.raises(ValueError, match="company_year_count"):
        construir_gold(Sesion(conexion), identificador)
    assert conexion.scalar(text("SELECT to_regclass('public.v_gold_indicador')")) is None


def test_pib_verifica_cobertura(conexion):
    if conexion.scalar(text("SELECT count(*) FROM public.bce_pib_nominal")):
        pytest.skip("Se requiere la base de integración vacía")
    with pytest.raises(ValueError, match="bce_cobertura"):
        construir_pib(Sesion(conexion))
    conexion.exec_driver_sql("""INSERT INTO public.bce_pib_nominal
        SELECT anio,100,'suma_trimestral_bruta','{}'::jsonb FROM generate_series(2012,2025) anio""")
    construir_pib(Sesion(conexion))
    assert conexion.scalar(text("SELECT count(*) FROM public.v_bce_pib_anual")) == 14


def test_modos_excluyentes():
    with pytest.raises(ValueError, match="solo vistas"):
        construir_gold(None, "a" * 64, solo_vistas=True, solo_pruebas=True)


def test_solo_pruebas_no_ejecuta_ddl(monkeypatch):
    from unittest.mock import MagicMock

    from etl.publicacion import vistas

    engine = MagicMock()
    c = engine.begin.return_value.__enter__.return_value
    c.scalar.side_effect = ["observatorio_local", "postgres", 1]
    c.execute.return_value.first.return_value = None
    monkeypatch.setattr(vistas, "instalar_vistas", lambda *_: pytest.fail("DDL en solo lectura"))
    resultado = construir_gold(engine, "a" * 64, solo_pruebas=True)
    c.exec_driver_sql.assert_called_once_with("SET TRANSACTION READ ONLY")
    assert resultado["models"] == 0 and resultado["tests"] == 3
