"""Dinero con coma decimal, id_empresa como texto, y transcodificacion UTF-16LE."""

from decimal import Decimal

import polars as pl

from etl.fuentes import reem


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


def _nested_original(tmp_path, csv_bytes, resource="empresas_2006_2011"):
    """ZIP original sintético de tres niveles con el CSV de un recurso."""
    import io
    import zipfile

    inner_name, leaf_name, csv_name = reem.ORIGINAL_MEMBERS[resource]
    leaf = io.BytesIO()
    with zipfile.ZipFile(leaf, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(csv_name, csv_bytes)
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(inner_name.removesuffix(".zip") + "/" + leaf_name, leaf.getvalue())
    original = tmp_path / "DATOS_ABIERTOS_REEM_2025.zip"
    with zipfile.ZipFile(original, "w") as archive:
        archive.writestr(reem.ORIGINAL_ROOT + inner_name, inner.getvalue())
    return original


def test_streamed_original_gives_the_same_result_as_the_csv_and_leaves_no_csv(
    tmp_path, monkeypatch
):
    rows = [
        "id_empresa;anio;ventas_totales;plazas_equiv;nota",
        '00011223344;2020;"4584,48";2,5;"a;b"',
        ";2020;1,0;1;",
        '00099887766;2021;10,0;3;""',
    ]
    text = "\r\n".join(rows) + "\r\n"
    for encoding, label in (("utf-8-sig", "utf8"), ("utf-16", "utf16")):
        base = tmp_path / label
        base.mkdir()
        monkeypatch.setattr(reem, "DESTINO", base / "plata")
        monkeypatch.setattr(reem, "SCRATCH", base / "scratch")
        csv_path = base / "empresas.csv"
        csv_path.write_bytes(text.encode(encoding))
        monkeypatch.setattr(reem, "ORIGINAL", base / "sin_original.zip")
        from_csv = reem.clean_resource(csv_path, "empresas_2006_2011", id_cols=("id_empresa",))
        frame_csv = pl.read_parquet(reem.DESTINO / "empresas_2006_2011.parquet")
        for artifact in reem.DESTINO.glob("empresas_2006_2011*"):
            artifact.unlink()
        monkeypatch.setattr(reem, "ORIGINAL", _nested_original(base, text.encode(encoding)))
        missing = base / "no_existe.csv"
        from_zip = reem.clean_resource(missing, "empresas_2006_2011", id_cols=("id_empresa",))
        assert from_zip == from_csv and from_zip.rows_rejected == 1
        assert pl.read_parquet(reem.DESTINO / "empresas_2006_2011.parquet").equals(frame_csv)
        assert not list((base / "scratch").rglob("*.csv"))
        assert not list((base / "scratch").rglob("*.parquet"))
        again = reem.clean_resource(missing, "empresas_2006_2011", id_cols=("id_empresa",))
        assert again == from_zip  # el checkpoint por huella del CSV se reutiliza
