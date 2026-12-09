"""Carga en PostgreSQL. Se omite si no hay una base disponible."""

import os

import pandas as pd
import pytest
from sqlalchemy import select, text

from etl.bd import schema
from etl.pipeline import load

URL = os.getenv("TEST_DATABASE_URL")


@pytest.fixture(scope="module")
def conexion():
    if not URL:
        pytest.skip("Sin TEST_DATABASE_URL: no hay base de datos para la prueba")
    with load.motor(URL).begin() as conexion:
        yield conexion
        conexion.rollback()


def empresas() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "expediente": 1,
                "ruc": "1790000000001",
                "nombre": "UNA S.A.",
                "ciiu": "J6201.01",
                "seccion_ciiu": "J",
                "division_ciiu": "J62",
                "grupo": "TEC",
                "provincia": "PICHINCHA",
                "es_holding": False,
            },
            {
                "expediente": 2,
                "ruc": None,
                "nombre": "OTRA S.A.",
                "ciiu": "G4711.01",
                "seccion_ciiu": "G",
                "division_ciiu": "G47",
                "grupo": "G",
                "provincia": "GUAYAS",
                "es_holding": False,
            },
        ]
    )


def test_la_migracion_publica_solo_las_vistas(conexion):
    assert conexion.scalar(text("SELECT to_regnamespace('oro') IS NULL"))
    existentes = {
        fila[0]
        for fila in conexion.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
    }
    tablas = {"empresa_referencia", "ficha", "documento", "indicador_sector"}
    vistas = {
        "empresa",
        "v_empresa",
        "v_empresa_referencia",
        "v_cifras_anuales",
        "ficha_vigente",
        "v_documento",
        "v_indicador_sector",
    }
    assert tablas | vistas | {"etl_alembic_version", "seccion_ciiu"} <= existentes
    for nombre in tablas | vistas:
        lectura = conexion.scalar(
            text("SELECT has_table_privilege('rol_api', :relacion, 'SELECT')"),
            {"relacion": f"public.{nombre}"},
        )
        assert lectura == (nombre in vistas)


def test_guarda_las_filas(conexion):
    assert load.guardar(conexion, schema.empresa, empresas()) == 2
    filtro = schema.empresa.c.expediente.in_([1, 2])
    assert conexion.execute(select(schema.empresa).where(filtro)).rowcount == 2


def test_repetir_la_carga_no_duplica_ni_pierde_cambios(conexion):
    load.guardar(conexion, schema.empresa, empresas())
    cambiadas = empresas()
    cambiadas.loc[0, "nombre"] = "UNA S.A. RENOMBRADA"
    load.guardar(conexion, schema.empresa, cambiadas)

    filtro = schema.empresa.c.expediente.in_([1, 2])
    columnas = (schema.empresa.c.expediente, schema.empresa.c.nombre)
    filas = conexion.execute(select(*columnas).where(filtro)).all()
    assert len(filas) == 2
    assert dict(filas)[1] == "UNA S.A. RENOMBRADA"


def test_los_nulos_llegan_como_nulos(conexion):
    load.guardar(conexion, schema.empresa, empresas())
    ruc = conexion.execute(
        select(schema.empresa.c.ruc).where(schema.empresa.c.expediente == 2)
    ).scalar()
    assert ruc is None
