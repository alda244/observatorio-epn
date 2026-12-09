"""Edicion vigente, linaje nov->dic y cuarentena de identidad en bi_ranking/bi_compania."""

from decimal import Decimal

import polars as pl
import pytest

from etl.pipeline.historical import attributes as at


@pytest.fixture
def atributos(tmp_path, monkeypatch):
    carpeta = tmp_path / "2025"
    carpeta.mkdir(parents=True)
    monkeypatch.setattr(at, "ATRIBUTOS", carpeta)
    monkeypatch.setattr(at, "DESTINO", tmp_path / "plata")
    return carpeta


def _bi_ranking_csv(path, filas):
    encabezado = "anio,expediente,posicion_general,activos,patrimonio,n_empleados"
    lineas = [encabezado] + [",".join(str(v) for v in fila) for fila in filas]
    path.write_text("\n".join(lineas) + "\n", encoding="utf-8")


def test_bi_ranking_usa_edicion_mas_reciente_y_marca_linaje(atributos):
    _bi_ranking_csv(
        atributos / "bi_ranking_2026-11-11.csv", [[2025, 1, 50, "100.50", "40.00", "5"]]
    )
    _bi_ranking_csv(
        atributos / "bi_ranking_2026-12-05.csv",
        [[2025, 1, 48, "100.50", "40.00", "5"], [2025, 2, 49, "200", "80", "3"]],
    )
    frame, quality = at.clean_bi_ranking()
    assert quality["edicion_vigente"] == "2026-12-05"
    assert frame.height == 2
    assert frame.schema["activos"] == at.MONEY
    assert frame.filter(pl.col("expediente") == 1)["activos"][0] == Decimal("100.500000")
    lineage = quality["ediciones_anteriores"]["2026-11-11"]
    assert lineage["filas_nuevas_en_vigente"] == 1
    assert lineage["filas_con_clave_repetida_y_algun_valor_distinto"] == 1


def test_bi_ranking_rechaza_identidad_invalida_sin_perder_filas_validas(atributos):
    _bi_ranking_csv(
        atributos / "bi_ranking_2026-12-05.csv",
        [[2025, 1, 1, "100", "40", "5"], [2025, 0, 2, "100", "40", "5"]],
    )
    frame, quality = at.clean_bi_ranking()
    assert frame.height == 1
    assert quality["filas_rechazadas"] == 1


def test_indicadores_sector_castea_ratios_y_dinero_a_nivel_de_seccion(atributos):
    (atributos / "indicadores_sector.csv").write_text(
        "anio,ciiu_n1,descripcion,liquidez_corriente,roe,gastos_financieros\n"
        '2018,A,"AGRICULTURA",264.59,0.90,25805.37\n',
        encoding="utf-8",
    )
    frame = at.clean_indicadores_sector()
    assert frame.height == 1
    assert frame["anio"][0] == 2018 and frame["ciiu_n1"][0] == "A"
    assert frame.schema["liquidez_corriente"] == pl.Float64
    assert frame.schema["gastos_financieros"] == at.MONEY


def test_bi_compania_valida_formato_de_ruc_sin_descartar_la_fila(atributos):
    (atributos / "bi_compania_2026-12-05.csv").write_text(
        "expediente,ruc,nombre,tipo,pro_codigo,provincia\n"
        "1,1790000000001,EMPRESA UNO,CIA,17,PICHINCHA\n"
        "2,no-es-ruc,EMPRESA DOS,CIA,17,PICHINCHA\n",
        encoding="utf-8",
    )
    frame, quality = at.clean_bi_compania()
    assert frame.height == 2
    assert quality["ruc_formato_invalido"] == 1
    fila2 = frame.filter(pl.col("expediente") == 2)
    assert fila2["ruc"][0] is None and fila2["ruc_original"][0] == "no-es-ruc"


def test_employment_decimal_integer_tokens_are_not_missing_or_rounded():
    from etl.pipeline.historical.attributes import employment_expr

    raw = pl.DataFrame({"n_empleados": ["9.00", "0", "9.000001", "-1", " +12.000 ", None]})
    assert raw.select(employment_expr())["n_empleados"].to_list() == [9, 0, None, None, 12, None]
