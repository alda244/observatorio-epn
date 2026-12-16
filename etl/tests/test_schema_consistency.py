"""Las columnas declaradas a mano en `bd/schema.py` y en la API no deben desalinearse
de lo que la base de datos real tiene. Se salta si no hay BD disponible."""

import os

import pytest
from sqlalchemy import create_engine, text

from etl.bd import schema

URL = os.getenv("TEST_DATABASE_URL")


@pytest.fixture(scope="module")
def conexion():
    if not URL:
        pytest.skip("Sin TEST_DATABASE_URL: no hay base de datos para la prueba")
    engine = create_engine(URL)
    with engine.connect() as conexion:
        yield conexion


def columnas_reales(conexion, tabla, esquema="public"):
    filas = conexion.execute(
        text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema=:esquema AND table_name=:tabla"
        ),
        {"esquema": esquema, "tabla": tabla},
    ).all()
    return {fila[0] for fila in filas}


@pytest.mark.parametrize(
    "tabla",
    ["empresa_referencia", "cifras_anuales", "ficha", "documento", "indicador_sector"],
)
def test_bd_schema_coincide_con_la_tabla_real(conexion, tabla):
    reales = columnas_reales(conexion, tabla)
    assert reales, f"La tabla public.{tabla} no existe en la base de datos conectada"
    declaradas = set(schema.metadata.tables[f"public.{tabla}"].columns.keys())
    assert declaradas == reales, (
        f"bd/schema.py desalineado de public.{tabla}: "
        f"solo en schema.py={declaradas - reales}, solo en BD={reales - declaradas}"
    )


@pytest.mark.parametrize(
    "vista,columnas_declaradas",
    [
        (
            "v_empresa",
            {
                "expediente",
                "ruc",
                "nombre",
                "ciiu",
                "ciiu_descripcion",
                "seccion_ciiu",
                "grupo",
                "provincia",
                "ciudad",
                "en_piloto",
                "estado_ficha",
                "division_ciiu",
                "tipo_compania",
                "region",
                "es_holding",
            },
        ),
        (
            "v_cifras_anuales",
            {
                "expediente",
                "anio",
                "ventas",
                "empleados",
                "tamano_derivado",
                "tiene_alerta",
                "motivo_alerta",
                "activo",
                "patrimonio",
                "utilidad_neta",
                "ingreso_total",
                "ingreso_total_no_reportado",
                "utilidad_no_reportada",
                "rank_grupo",
                "en_universo_ese_anio",
            },
        ),
        (
            "ficha_vigente",
            {
                "expediente",
                "url_oficial",
                "tagline",
                "tagline_fuente",
                "descripcion",
                "descripcion_fuente",
                "productos_servicios",
                "productos_fuente",
                "correo_corporativo",
                "telefono",
                "redes",
                "logo_url",
                "direccion",
                "fuente_tipo",
                "fecha_captura",
                "estado",
            },
        ),
    ],
)
def test_api_companies_repository_coincide_con_la_vista(conexion, vista, columnas_declaradas):
    """Las columnas que `api/src/api/repositories/companies.py` declara a mano
    deben existir todas en la vista real (puede exponer más, nunca menos)."""
    reales = columnas_reales(conexion, vista)
    assert reales, f"La vista public.{vista} no existe en la base de datos conectada"
    faltantes = columnas_declaradas - reales
    assert not faltantes, f"companies.py referencia columnas inexistentes en {vista}: {faltantes}"
