from decimal import Decimal

import pytest

from etl.fuentes.sri_ventas import (
    Dictionary,
    SchemaError,
    compact_series,
    equivalent_columns,
    fingerprint,
    identities,
    parse_amount,
    read_year,
    sniff,
    to_decimal,
    year_profile,
)

OLD = ("AÑO|MES|CODIGO_SECTOR_N1|PROVINCIA|CANTON|VENTAS_NETAS_TARIFA_12|VENTAS_NETAS_TARIFA_0|"
       "EXPORTACIONES|COMPRAS_NETAS_TARIFA_12|COMPRAS_NETAS_TARIFA_0|IMPORTACIONES|COMPRAS_RISE|"
       "TOTAL_COMPRAS|TOTAL_VENTAS")  # fmt: skip
NEW_2025 = ("AÑO,MES,CODIGO_SECTOR_N1,PROVINCIA,CANTON,VENTAS_NETAS_TARIFA_GRAVADA,"
            "VENTAS_NETAS_TARIFA_0,VENTAS_NETAS_TARIFA_VARIABLE,VENTAS_NETAS_TARIFA_5,"
            "EXPORTACIONES,COMPRAS_NETAS_TARIFA_GRAVADA,COMPRAS_NETAS_TARIFA_0,IMPORTACIONES,"
            "COMPRAS_RISE,TOTAL_VENTAS,TOTAL_COMPRAS")  # fmt: skip
GRAVADA = "Valor registrado de todas las operaciones gravadas con tarifa diferente de cero"


def _dictionary() -> Dictionary:
    old = {c: f"def {c}" for c in OLD.split("|")}
    old["VENTAS_NETAS_TARIFA_12"] = GRAVADA
    new = {c: f"def {c}" for c in NEW_2025.split(",")}
    new["VENTAS_NETAS_TARIFA_GRAVADA"] = GRAVADA
    return Dictionary(
        editions={
            "Hasta 2024": {"identificador": "DD-04-2021-V01", "variables": old},
            "Desde 2025": {"identificador": "DD-17-2025-V01", "variables": new},
        }
    )


def _write(tmp_path, name, text, encoding):
    path = tmp_path / name
    path.write_bytes(text.encode(encoding))
    return path


def test_amounts_keep_decimal_precision_and_missing_values():
    assert parse_amount("1655527,9700") == 16555279700
    assert parse_amount("36631,46") == 366314600
    assert parse_amount(",0000") == 0  # ediciones antiguas sin parte entera
    assert parse_amount("") is None  # vacío: faltante, no cero
    assert to_decimal(parse_amount("228493157511,55")) == Decimal("228493157511.55")
    with pytest.raises(ValueError):
        parse_amount("1.234,56")
    with pytest.raises(ValueError):
        parse_amount("1,123456")


def test_reads_pipe_latin1_and_quoted_bom_crlf_by_column_name(tmp_path):
    old = _write(
        tmp_path, "sri_ventas_2024.csv",
        f"{OLD}\n2024|1|J|PICHINCHA|QUITO|100,5000|20,0000|5,0000|1|1|1|1|3|125,5000\n"
        "2024|1|G|AZUAY|CUENCA|1|0|,0000|0|0|0|0|0|1\n",
        "latin-1",
    )  # fmt: skip
    new = _write(
        tmp_path, "sri_ventas_2025.csv",
        "﻿" + NEW_2025 + '\r\n2025,1,9,PICHINCHA,QUITO,"36631,46",0,0,0,0,"55312,93",'
        '"994,98",0,"1656,58","36631,46","57964,49"\r\n',
        "utf-8",
    )  # fmt: skip
    assert sniff(old.read_bytes()) == ("latin-1", "|") or sniff(old.read_bytes())[1] == "|"
    assert sniff(new.read_bytes()) == ("utf-8-sig", ",")
    data_old = read_year(old, 2024, _dictionary())
    data_new = read_year(new, 2025, _dictionary())
    first = data_old.rows[0]
    assert first["ventas_netas_tarifa_gravada"] == 1005000  # desde TARIFA_12
    assert first["ventas_netas_tarifa_variable"] is None  # columna inexistente en 2024
    assert first["total_ventas_original"] == "125,5000"
    assert data_new.rows[0]["total_compras"] == 579644900  # columnas en otro orden
    assert data_new.rows[0]["sector"] == "9"


def test_equivalence_uses_dictionary_definitions_not_suffixes():
    assert equivalent_columns(_dictionary()) == {
        "VENTAS_NETAS_TARIFA_12": "VENTAS_NETAS_TARIFA_GRAVADA"
    }


def test_rejects_incompatible_schema_duplicates_and_other_years(tmp_path):
    bad_header = _write(tmp_path, "a.csv", OLD.replace("EXPORTACIONES", "EXPORT") + "\n", "latin-1")
    with pytest.raises(SchemaError, match="faltan"):
        read_year(bad_header, 2024, _dictionary())
    wrong_edition = _write(tmp_path, "b.csv", OLD + "\n", "latin-1")
    with pytest.raises(SchemaError):
        read_year(wrong_edition, 2025, _dictionary())  # 2025 exige la edición nueva
    row = "2024|1|J|PICHINCHA|QUITO|1|1|1|1|1|1|1|1|3"
    duplicate = _write(tmp_path, "c.csv", f"{OLD}\n{row}\n{row}\n", "latin-1")
    with pytest.raises(ValueError, match="duplicada"):
        read_year(duplicate, 2024, _dictionary())
    other_year = _write(tmp_path, "d.csv", f"{OLD}\n{row.replace('2024', '2023', 1)}\n", "latin-1")
    with pytest.raises(ValueError, match="fuera de rango"):
        read_year(other_year, 2024, _dictionary())
    short = _write(tmp_path, "e.csv", f"{OLD}\n2024|1|J\n", "latin-1")
    with pytest.raises(ValueError, match="campos"):
        read_year(short, 2024, _dictionary())


def test_profile_reports_missing_months_empty_sector_and_identities(tmp_path):
    text = (
        f"{OLD}\n"
        "2024|1|J|PICHINCHA|QUITO|100|20|5|0|0|0|0|0|125\n"  # total = gravada + 0 + exportaciones
        "2024|2||PICHINCHA|QUITO|10|0|0|0|0|0|0|0|12\n"  # sector vacío y residuo de 2
        "2024|3|V|GUAYAS|GUAYAQUIL|1|1||0|0|0|0|0|2\n"  # exportaciones vacías
    )
    data = read_year(_write(tmp_path, "f.csv", text, "latin-1"), 2024, _dictionary())
    profile = year_profile(data)
    assert profile["meses_ausentes"] == list(range(4, 13))
    assert profile["sector_vacio"] == {"filas": 1, "total_ventas_usd": "12"}
    assert profile["codigos_no_ciiu"] == {"V": 1}
    assert profile["celdas_vacias"] == {"exportaciones": 1}
    identity = profile["identidades"]["total = gravada + tarifa_0 + exportaciones"]
    assert identity["filas_que_cumplen"] == 1 and identity["filas_evaluables"] == 2
    assert identity["residuo_total_usd"] == "2"
    assert (
        profile["identidades"]["total = gravada + tarifa_0 + variable + tarifa_5 + exportaciones"]
        is None
    )  # 2024 no publica tarifa variable ni 5 %


def test_compact_series_is_deterministic_and_keeps_province_and_canton_separate(tmp_path):
    text = (
        f"{OLD}\n2024|1|J|PICHINCHA|QUITO|1|0|0|0|0|0|0|0|1\n"
        "2024|1|J|PICHINCHA|CAYAMBE|2|0|0|0|0|0|0|0|2\n"
    )
    data = read_year(_write(tmp_path, "g.csv", text, "latin-1"), 2024, _dictionary())
    first, second = compact_series([data]), compact_series([data])
    assert first == second and fingerprint(*first) == fingerprint(*second)
    index, keys, values = first
    assert index["provincias"] == ["PICHINCHA"]
    assert index["cantones"] == [[0, "CAYAMBE"], [0, "QUITO"]]
    assert len(keys) == 2 * 5 * 2 and len(values) == 2 * len(index["medidas"]) * 8
    assert identities(data.rows)["total = gravada + tarifa_0"]["filas_que_cumplen"] == 2


def test_invalid_file_keeps_last_valid_output_and_writes_diagnostic(tmp_path, monkeypatch):
    import json

    import typer

    from etl.commands import sri_sales

    bronze, silver = tmp_path / "bronce", tmp_path / "plata"
    (bronze / "2024").mkdir(parents=True)
    (bronze / "SRI_Diccionario_Ventas.xlsx").write_bytes(b"")
    good = f"{OLD}\n2024|1|J|PICHINCHA|QUITO|1|0|0|0|0|0|0|0|1\n"
    (bronze / "2024/sri_ventas_2024.csv").write_bytes(good.encode("latin-1"))
    monkeypatch.setattr(sri_sales, "BRONZE", bronze)
    monkeypatch.setattr("etl.fuentes.sri_ventas.read_dictionary", lambda path: _dictionary())
    sri_sales.historico_ventas_sri(anios=None, destino=silver)
    before = (silver / "serie_medidas.bin").read_bytes()
    bad = good.replace("|QUITO|1|", "|QUITO|1.5|")
    (bronze / "2024/sri_ventas_2024.csv").write_bytes(bad.encode("latin-1"))
    with pytest.raises(typer.Exit):
        sri_sales.historico_ventas_sri(anios=None, destino=silver)
    assert (silver / "serie_medidas.bin").read_bytes() == before
    diagnostic = json.loads((silver / "diagnostico.json").read_text())
    assert diagnostic["anio"] == 2024 and "Importe inválido" in diagnostic["error"]
