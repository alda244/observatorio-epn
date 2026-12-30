import json

from etl.commands.monitoring import context_quality


def _write(root, relative, data):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_context_quality_reports_each_available_source(tmp_path):
    _write(tmp_path, "senadi/patentes/agregado.json", {
        "solicitudes": 10, "fechas_fuera_de_su_hoja": 0,
        "anios": {"2020": {"completo": True}, "2021": {"completo": False}},
    })  # fmt: skip
    _write(tmp_path, "sercop/nacional/agregado.json", {"paquetes": [
        {"anio": 2015, "diagnostico_atipicos": {"contratos": 2, "monto_usd": "2500000000000",
                                                "razon_entera": 1,
                                                "razon_cercana_a_potencia_de_diez": 1}},
        {"anio": 2016, "diagnostico_atipicos": {"contratos": 1, "monto_usd": "0",
                                                "razon_entera": 1,
                                                "razon_cercana_a_potencia_de_diez": 0}},
    ]})  # fmt: skip
    rows = {r["fuente"]: r for r in context_quality(tmp_path)}
    assert set(rows) == {"Propiedad industrial (SENADI)", "Contratación pública nacional (SERCOP)"}
    assert rows["Propiedad industrial (SENADI)"]["cobertura"] == "2020–2021"
    assert "Años incompletos: 2021" in rows["Propiedad industrial (SENADI)"]["alertas"]
    sercop = rows["Contratación pública nacional (SERCOP)"]
    assert sercop["alertas"].startswith("3 contratos atípicos (2.500 mil millones USD")
    assert "2 con razón entera y 1 cercana" in sercop["alertas"]


def test_context_quality_is_empty_without_artifacts(tmp_path):
    assert context_quality(tmp_path) == []
