"""Public layout: catalog integrity and real Gold immutability without persisted fixtures."""

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from etl import config


@pytest.fixture
def connection():
    if os.getenv("PUBLIC_LAYOUT_TESTS") != "1":
        pytest.skip("Opt-in public schema checks; only rejected writes and outer rollback")
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as c:
            transaction = c.begin()
            try:
                yield c
            finally:
                transaction.rollback()
    finally:
        engine.dispose()


def test_all_sections_preserve_history_and_reject_unknown_section(connection):
    c = connection
    assert c.scalar(text("SELECT count(*) FROM public.seccion_ciiu")) == 21
    assert c.scalar(text("SELECT nombre FROM public.seccion_ciiu WHERE codigo='J'")) == (
        "Información y comunicación"
    )
    before = c.scalar(text("SELECT count(*) FROM public.indicador_sector"))
    with pytest.raises(DBAPIError) as caught, c.begin_nested():
        c.execute(
            text("""INSERT INTO public.indicador_sector(anio,seccion_ciiu,indicador)
            VALUES(2025,'Z','invalid_section_fixture')""")
        )
    assert caught.value.orig.sqlstate == "23503"
    assert c.scalar(text("SELECT count(*) FROM public.indicador_sector")) == before


def test_moved_gold_trigger_still_blocks_inserts_into_validated_release(connection):
    c = connection
    key = c.scalar(text("SELECT release_key FROM public.v_gold_release WHERE active"))
    with pytest.raises(DBAPIError) as caught, c.begin_nested():
        c.execute(
            text("""INSERT INTO public.gold_empresa
            SELECT * FROM public.gold_empresa WHERE release_key=:key
            ORDER BY expediente LIMIT 1"""),
            {"key": key},
        )
    assert caught.value.orig.sqlstate == "P0001"
