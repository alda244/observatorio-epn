"""Endpoint de ventas del formulario 104 con un artefacto mínimo en el formato del ETL."""

import json
from array import array

import pytest

MEASURES = ["total_ventas", "exportaciones", "ventas_netas_tarifa_gravada",
            "ventas_netas_tarifa_0", "ventas_netas_tarifa_variable", "ventas_netas_tarifa_5",
            "total_compras", "importaciones"]  # fmt: skip
NULL = -(2**63)
S = 10_000


def _artifact(tmp_path, rows):
    meta = {
        "fuente": "SRI", "formulario": "104", "url": "https://www.sri.gob.ec/datasets",
        "fichas_catalogo": {}, "licencia": "CC BY", "licencia_por_anio": {"2024": "cc-by"},
        "redistribucion_csv": [2024, 2025], "atribucion": "Fuente: SRI", "unidad": "USD",
        "grano": "mes", "periodo": {}, "archivos": {}, "procesado": "2026-12-26",
        "limites": "agregados", "huella": "h", "escala": S, "nulo": NULL,
        "orden_bytes": "little", "medidas": MEASURES, "filas": len(rows),
        "provincias": ["BOLIVAR", "PICHINCHA"],
        "cantones": [[0, "GUARANDA"], [1, "CAYAMBE"], [1, "QUITO"]],
        "sectores": ["", "G", "J"],
    }  # fmt: skip
    keys, values = array("h"), array("q")
    for row in sorted(rows):
        keys.extend(row[:5])
        values.extend(row[5])
    (tmp_path / "serie.json").write_text(json.dumps(meta))
    (tmp_path / "serie_claves.bin").write_bytes(keys.tobytes())
    (tmp_path / "serie_medidas.bin").write_bytes(values.tobytes())


def _m(total, exports=0, compras=0):
    return (total * S, exports * S, total * S, 0, NULL, NULL, compras * S, 0)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from api.main import app

    return TestClient(app)  # sin lifespan: no precalienta cachés de la base


@pytest.fixture
def sales_client(client, tmp_path, monkeypatch):
    from api.repositories import sri_sales

    rows = [
        (2024, 1, 1, 2, 2, _m(100, 10)), (2024, 1, 1, 1, 1, _m(50)),
        (2024, 2, 1, 2, 2, _m(80)), (2024, 3, 0, 0, 0, _m(5)),
        (2025, 1, 1, 2, 2, _m(150, 20)), (2025, 1, 1, 1, 1, _m(30)),
        (2025, 2, 1, 2, 2, _m(0)), (2025, 1, 0, 0, 1, _m(7)),
    ]  # fmt: skip
    _artifact(tmp_path, rows)
    monkeypatch.setattr(sri_sales, "sri_sales_dir", lambda: tmp_path)
    sri_sales._load.cache_clear()
    sri_sales._sales.cache_clear()
    return client


def test_national_ytd_compares_same_months_only(sales_client):
    body = sales_client.get("/v1/contexto/ventas-sri", params={"anio": 2025}).json()
    acc = body["acumulado"]
    assert acc["meses"] == [1, 2] and acc["meses_faltantes_anio_anterior"] == []
    total = acc["medidas"]["total_ventas"]
    assert total["actual"] == "187" and total["anterior"] == "230"  # sin marzo de 2024
    assert total["variacion"] == "-0.186957"
    assert acc["medidas"]["ventas_netas_tarifa_variable"]["motivo_no_calculable"] == (
        "celdas vacías en el periodo"
    )
    assert body["redistribucion_csv"] == [2024, 2025]
    assert acc["medidas"]["ventas_netas_tarifa_variable"]["incompleta"] is True
    assert total["incompleta"] is False


def test_province_and_canton_are_not_summed_and_canton_needs_province(sales_client):
    get = sales_client.get
    province = get("/v1/contexto/ventas-sri", params={"anio": 2025, "provincia": "PICHINCHA"})
    canton = get("/v1/contexto/ventas-sri",
                 params={"anio": 2025, "provincia": "PICHINCHA", "canton": "QUITO"})  # fmt: skip
    assert province.json()["acumulado"]["medidas"]["total_ventas"]["actual"] == "180"
    assert canton.json()["acumulado"]["medidas"]["total_ventas"]["actual"] == "150"
    alone = get("/v1/contexto/ventas-sri", params={"canton": "QUITO"})
    assert alone.status_code == 400 and "provincia" in alone.json()["detail"]
    assert get("/v1/contexto/ventas-sri", params={"provincia": "MARTE"}).status_code == 400


def test_combined_filters_breakdown_and_zero_base(sales_client):
    get = sales_client.get
    body = get("/v1/contexto/ventas-sri",
               params={"anio": 2025, "provincia": "PICHINCHA", "sector": "J",
                       "desglose": "canton"}).json()  # fmt: skip
    assert body["acumulado"]["medidas"]["total_ventas"]["actual"] == "150"
    rows = body["desglose"]["filas"]
    assert [r["nombre"] for r in rows] == ["QUITO"]
    assert rows[0]["total_ventas_anio_anterior"] == "180"
    sectors = get("/v1/contexto/ventas-sri", params={"anio": 2025, "desglose": "sector"}).json()
    names = {r["nombre"].split(" · ")[0] for r in sectors["desglose"]["filas"]}
    assert names == {"G", "J"}
    zero = get("/v1/contexto/ventas-sri",
               params={"anio": 2025, "provincia": "BOLIVAR", "sector": "G"}).json()  # fmt: skip
    medidas = zero["acumulado"]["medidas"]["total_ventas"]
    assert medidas["variacion"] is None
    assert medidas["motivo_no_calculable"] == "base cero o negativa: variación no calculable"


def test_missing_artifact_and_invalid_parameters(client, tmp_path, monkeypatch):
    from api.repositories import sri_sales

    monkeypatch.setattr(sri_sales, "sri_sales_dir", lambda: tmp_path / "no")
    assert client.get("/v1/contexto/ventas-sri").status_code == 503
    assert client.get("/v1/contexto/ventas-sri", params={"sector": "x;"}).status_code == 400
    assert client.get("/v1/contexto/ventas-sri", params={"desglose": "empresa"}).status_code == 400


def test_real_data_matches_an_independent_reading_of_the_official_csv(client):
    """Opt-in (`SRI_SALES_REAL=1`): recalcula desde los CSV de Bronce con polars, sin el lector
    del ETL, y compara con el API (filas por año, claves únicas, nacional, Pichincha y Quito)."""
    import os
    from decimal import Decimal

    if os.getenv("SRI_SALES_REAL") != "1":
        pytest.skip("Opt-in: requiere los CSV oficiales en Bronce y la serie procesada")
    import polars as pl

    from api.config import data_root
    from api.repositories import sri_sales

    sri_sales._load.cache_clear()
    sri_sales._sales.cache_clear()
    bronze = data_root() / "crudo/sri/ventas"
    expected_rows = {2024: 49852, 2025: 47784, 2026: 37953}
    for year, rows in expected_rows.items():
        raw = (bronze / str(year) / f"sri_ventas_{year}.csv").read_bytes()
        text = raw.decode("utf-8-sig") if raw.startswith(b"\xef\xbb\xbf") else raw.decode("latin-1")
        sep = "|" if text.split("\n", 1)[0].count("|") > 1 else ","
        frame = pl.read_csv(text.encode(), separator=sep, infer_schema_length=0)
        assert frame.height == rows
        assert (
            frame.select(["AÑO", "MES", "PROVINCIA", "CANTON", "CODIGO_SECTOR_N1"])
            .is_duplicated()
            .sum()
            == 0
        )

        def total(df, column="TOTAL_VENTAS"):
            return sum(Decimal(v.replace(",", ".")) for v in df[column].to_list() if v)

        national = client.get("/v1/contexto/ventas-sri", params={"anio": year}).json()
        acc = national["acumulado"]["medidas"]
        assert Decimal(acc["total_ventas"]["actual"]) == total(frame)
        assert Decimal(acc["exportaciones"]["actual"]) == total(frame, "EXPORTACIONES")
        pichincha = frame.filter(pl.col("PROVINCIA") == "PICHINCHA")
        quito = pichincha.filter(pl.col("CANTON") == "QUITO")
        api_p = client.get("/v1/contexto/ventas-sri",
                           params={"anio": year, "provincia": "PICHINCHA"}).json()  # fmt: skip
        quito_params = {"anio": year, "provincia": "PICHINCHA", "canton": "QUITO"}
        api_q = client.get("/v1/contexto/ventas-sri", params=quito_params).json()
        assert Decimal(api_p["acumulado"]["medidas"]["total_ventas"]["actual"]) == total(pichincha)
        assert Decimal(api_q["acumulado"]["medidas"]["total_ventas"]["actual"]) == total(quito)
        assert total(quito) < total(pichincha)
        if year == 2025:
            empty = frame.filter(pl.col("CODIGO_SECTOR_N1").fill_null("") == "")
            assert empty.height == 96 and total(empty) == Decimal("264476.68")
            assert total(frame) - total(frame, "EXPORTACIONES") == Decimal("228493157511.55")
    months_2026 = national["meses_disponibles"]["2026"]
    assert months_2026 == list(range(1, 10))
