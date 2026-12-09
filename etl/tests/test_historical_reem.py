"""Dinero con coma decimal, id_empresa como texto, y transcodificacion UTF-16LE."""

from decimal import Decimal

import polars as pl

from etl.pipeline.historical import reem


def _write_csv(path, header, filas):
    lineas = [";".join(header)] + [";".join(str(v) for v in f) for f in filas]
    path.write_text("\r\n".join(lineas) + "\r\n", encoding="utf-8")


def test_dinero_con_coma_decimal_y_id_empresa_se_conserva_como_texto(tmp_path):
    path = tmp_path / "empresas.csv"
    _write_csv(
        path,
        ["id_empresa", "anio", "ventas_totales", "plazas_equiv"],
        [["00011223344", "2020", "4584,48", "2,5"]],
    )
    lf, _ = reem._clean_lazy(reem._lazy_frame(path), id_cols=("id_empresa",))
    frame = lf.collect()
    assert frame["id_empresa"][0] == "00011223344"  # ceros a la izquierda intactos
    assert frame.schema["ventas_totales"] == pl.Decimal(38, 6)
    assert frame["ventas_totales"][0] == Decimal("4584.480000")
    assert frame["plazas_equiv"][0] == 2.5
    assert not frame["identidad_invalida"][0]


def test_fila_sin_id_empresa_queda_marcada_invalida(tmp_path):
    path = tmp_path / "empresas.csv"
    _write_csv(path, ["id_empresa", "anio", "ventas_totales"], [["", "2020", "0"]])
    lf, _ = reem._clean_lazy(reem._lazy_frame(path), id_cols=("id_empresa",))
    assert lf.collect()["identidad_invalida"][0]


def test_recurso_sin_columna_anio_no_falla(tmp_path):
    path = tmp_path / "establecimientos.csv"
    _write_csv(path, ["id_empresa", "id_unidad_local", "plazas_equiv"], [["1", "1", "3"]])
    lf, _ = reem._clean_lazy(reem._lazy_frame(path), id_cols=("id_empresa", "id_unidad_local"))
    frame = lf.collect()
    assert "anio" not in frame.columns
    assert not frame["identidad_invalida"][0]


def test_transcodifica_utf16le_a_utf8_en_escenario_temporal_y_lo_borra(tmp_path, monkeypatch):
    monkeypatch.setattr(reem, "SCRATCH", tmp_path / "_scratch")
    origen = tmp_path / "ESTABLECIMIENTOS_2025.csv"
    contenido = "id_empresa;id_unidad_local\r\n1;1\r\n"
    origen.write_bytes(contenido.encode("utf-16"))  # con BOM, como los archivos reales
    assert reem._is_utf16(origen)

    convertido, es_temporal = reem._ensure_utf8(origen)
    assert es_temporal
    assert convertido.read_bytes().decode("utf-8-sig") == contenido
    convertido.unlink()  # limpieza que hace clean_resource() en el flujo real


def test_bom_utf8_se_quita_del_nombre_de_la_primera_columna(tmp_path):
    path = tmp_path / "empresas.csv"
    path.write_bytes("﻿id_empresa;anio\r\n1;2025\r\n".encode())
    lf = reem._lazy_frame(path)
    assert lf.collect_schema().names()[0] == "id_empresa"
