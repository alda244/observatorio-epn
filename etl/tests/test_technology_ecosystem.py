from etl.procesamiento.technology_ecosystem import (
    atypical_employment,
    procurement_share,
    yearly_series,
)


def _row(company, year, sales, employees):
    return {"expediente": company, "anio": year, "ventas": sales, "empleados": employees}


def test_atypical_employment_rule_flags_low_productivity_and_jumps():
    rows = [
        _row(1, 2020, 1_000_000, 8000),  # 125 USD por empleado
        _row(1, 2021, 1_100_000, 20),
        _row(2, 2020, 50_000_000, 900),
        _row(2, 2021, 52_000_000, 950),
        _row(3, 2019, 9_000_000, 40), _row(3, 2020, 9_000_000, 45),
        _row(3, 2021, 9_500_000, 4000),  # más de 10 veces su mediana
    ]  # fmt: skip
    assert atypical_employment(rows) == {(1, 2020), (3, 2021)}


def test_yearly_series_keeps_raw_and_clean_employment_and_counts_reported_sales():
    rows = [_row(1, 2020, 0, 10), _row(2, 2020, 300, 5000), _row(3, 2020, 700, 20),
            _row(4, 2020, None, None)]  # fmt: skip
    indicators = {(2020, "margen_neto"): [0.1, 0.3, None]}
    entry = yearly_series(rows, indicators, {(2, 2020)})[0]
    assert entry["empresas_con_ventas"] == 3  # el cero cuenta como declarado
    assert entry["ventas_totales_usd"] == 1000 and entry["cr4"] == 1.0
    assert (entry["empleo_declarado"], entry["empleo_depurado"]) == (5030, 30)
    assert entry["empleo_atipico_excluido"] == 1 and entry["mediana_margen_neto"] == 0.2


def test_procurement_share_attributes_process_once_by_supplier_group():
    processes = [
        {"anio": 2024, "monto_adjudicado": "100", "proveedores": ["EC-RUC-1790000000001"]},
        {"anio": 2024, "monto_adjudicado": "300", "proveedores": ["EC-RUC-0990000000001",
                                                                  "EC-RUC-1790000000001"]},
        {"anio": 2024, "monto_adjudicado": "600", "proveedores": ["EC-RUC-1700000000001"]},
    ]  # fmt: skip
    cohort = {"1790000000001": "TEC", "0990000000001": "G"}
    entry = procurement_share(processes, cohort)[0]
    assert entry["procesos_con_empresa_de_la_cohorte"] == 2
    assert entry["procesos_con_empresa_tec"] == 2
    assert entry["participacion_monto_cohorte"] == 0.4 and entry["participacion_monto_tec"] == 0.4
