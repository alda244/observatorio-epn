"""Homologacion por ramo, cuarentena de identidad y tabla de linaje de cuentas."""

from decimal import Decimal

import polars as pl
import pytest

from etl.pipeline.historical import financial_statements as fs


def _write_ramo(tmp_path, anio, ramo, filas, cuentas):
    """Escribe un balances_<anio>_<ramo>.txt + catalogo_<anio>_<ramo>.txt latin-1."""
    carpeta = tmp_path / str(anio)
    carpeta.mkdir(parents=True, exist_ok=True)
    columnas = ["AÑO", "EXPEDIENTE", "RUC", "NOMBRE", "RAMA_ACTIVIDAD", "DESCRIPCION_RAMA", "CIIU"]
    columnas += [f"CUENTA_{c}" for c in cuentas]
    lineas = ["\t".join(columnas)]
    for fila in filas:
        lineas.append("\t".join(str(v) for v in fila))
    (carpeta / f"balances_{anio}_{ramo}.txt").write_bytes(
        ("\n".join(lineas) + "\n").encode("latin-1")
    )
    catalogo = "\n".join(f"{code}\t{label}" for code, label in cuentas.items())
    (carpeta / f"catalogo_{anio}_{ramo}.txt").write_bytes((catalogo + "\n").encode("latin-1"))


@pytest.fixture
def crudo_scvs(tmp_path, monkeypatch):
    base = tmp_path / "estados_financieros"
    monkeypatch.setattr(fs, "CRUDO_SCVS", tmp_path)
    return base


@pytest.mark.parametrize("year", [2012, 2016, 2025, 2026])
def test_periodo_de_edicion_en_pipeline_historico(crudo_scvs, year):
    rows = [
        [y, i, "1790000000001", "FIXTURE", "J", "TIC", "J6201", "100", "40", "60"]
        for i, y in enumerate((year, year + 1), 1)
    ]
    _write_ramo(crudo_scvs, year, 1, rows, {"1": "ACTIVO", "2": "PASIVO", "3": "PATRIMONIO NETO"})
    accepted, rejected, _ = fs.clean_year(year)
    assert accepted["anio"].to_list() == [year]
    assert rejected.height == 1 and rejected["rejection_reason"][0] == "identidad_invalida"


def test_alias_no_mezcla_conceptos_entre_ramos(crudo_scvs):
    # Ramo 1: codigo 3 = PATRIMONIO NETO (concepto correcto). Ramo 2: mismo
    # codigo significa otra cosa -> el alias debe quedar nulo para el ramo 2,
    # no heredar el valor como si fuera patrimonio.
    _write_ramo(
        crudo_scvs,
        2020,
        1,
        [[2020, 10, "1790000000001", "EMPRESA UNO", "J", "TIC", "J6201", "100", "40", "60"]],
        {"1": "ACTIVO", "2": "PASIVO", "3": "PATRIMONIO NETO"},
    )
    _write_ramo(
        crudo_scvs,
        2020,
        2,
        [[2020, 20, "1790000000002", "EMPRESA DOS", "K", "SEGUROS", "K6511", "500", "200", "999"]],
        {"1": "ACTIVO", "2": "PASIVO", "3": "ACTIVO CON PARTES RELACIONADAS LOCALES"},
    )
    accepted, rejected, result = fs.clean_year(2020)
    assert rejected.height == 0
    fila1 = accepted.filter(pl.col("expediente") == 10)
    fila2 = accepted.filter(pl.col("expediente") == 20)
    assert fila1["patrimonio"][0] == Decimal("60.000000")
    assert fila2["patrimonio"][0] is None
    assert fila2["cuenta_3"][0] == Decimal("999.000000")
    assert "patrimonio" in result.quality["homologacion"]["conceptos_sin_codigo_por_ramo"]["2"]


def test_resuelve_codigo_por_etiqueta_aunque_cambie_entre_familias_de_catalogo(crudo_scvs):
    # Familia "extendida": ACTIVO/PASIVO/PATRIMONIO viven en los codigos
    # 499/599/698, no en 1/2/3 (causa real de los nulos masivos 2014-2021:
    # un alias fijo a "1" hubiera leido una columna que no existe para este
    # ramo y dejado "activo" nulo aunque el dato si estaba en el archivo).
    _write_ramo(
        crudo_scvs,
        2018,
        2,
        [[2018, 30, "1790000000003", "EMPRESA", "G", "COMERCIO", "G4100", "700", "300", "400"]],
        {"499": "TOTAL ACTIVO", "599": "TOTAL PASIVOS", "698": "TOTAL PATRIMONIO NETO"},
    )
    accepted, rejected, result = fs.clean_year(2018)
    assert rejected.height == 0
    fila = accepted.filter(pl.col("expediente") == 30)
    assert fila["activo"][0] == Decimal("700.000000")
    assert fila["pasivo"][0] == Decimal("300.000000")
    assert fila["patrimonio"][0] == Decimal("400.000000")
    assert result.quality["balance_descuadrado"] == 0


def test_codigo_ambiguo_sin_jerarquia_verificable_queda_sin_codigo_y_se_reporta(crudo_scvs):
    # Clasico 2012: "IMPUESTO A LA RENTA CAUSADO" aparece en el codigo de
    # operaciones continuadas (63) Y en el de discontinuadas (76). Ninguno
    # es prefijo numerico del otro (son hermanos, no un total y su detalle),
    # asi que no hay jerarquia verificable en el catalogo: el concepto queda
    # SIN CODIGO en vez de adivinar cual de los dos usar, y ambos candidatos
    # quedan listados para revision contable.
    _write_ramo(
        crudo_scvs,
        2012,
        1,
        [[2012, 40, "1790000000004", "EMPRESA", "C", "INDUSTRIA", "C1010", "50", "99"]],
        {"63": "IMPUESTO A LA RENTA CAUSADO", "76": "IMPUESTO A LA RENTA CAUSADO"},
    )
    accepted, _, result = fs.clean_year(2012)
    assert "impuesto_renta_causado" not in accepted.columns
    assert result.quality["homologacion"]["conceptos_ambiguos_sin_jerarquia_por_ramo"]["1"][
        "impuesto_renta_causado"
    ] == ["63", "76"]


def test_total_del_activo_y_pasivo_se_leen_directo_sin_derivar(crudo_scvs):
    # Catalogo real 2014 (ramo 2): el total declarado es literalmente
    # "TOTAL DEL  ACTIVO"/"TOTAL DEL PASIVO" (con "DEL"), no "TOTAL ACTIVO".
    # Si esa variante no se acepta, el concepto cae al fallback de sumar
    # corriente+no_corriente -- que aqui subestima el pasivo real (la
    # empresa reporta pasivo no_corriente en 0 pero el total declarado es
    # mayor), produciendo un balance_descuadrado inventado por homologacion,
    # no por la fuente. El codigo propio del catalogo es siempre la
    # autoridad; derivar es solo el respaldo cuando no existe. Los
    # subtotales (100+200=300, 50+0=50) se dejan DISTINTOS de los totales
    # directos (900, 500) para probar que no se usa la suma.
    _write_ramo(
        crudo_scvs,
        2014,
        2,
        [
            [
                2014,
                60,
                "1790000000007",
                "EMPRESA",
                "G",
                "COMERCIO",
                "G4100",
                "100",
                "200",
                "900",
                "50",
                "0",
                "500",
                "400",
            ]
        ],
        {
            "345": "TOTAL ACTIVOS CORRIENTES",
            "498": "TOTAL ACTIVOS NO CORRIENTES",
            "499": "TOTAL DEL  ACTIVO",
            "539": "TOTAL PASIVOS CORRIENTES",
            "569": "TOTAL PASIVOS NO CORRIENTES",
            "599": "TOTAL DEL PASIVO",
            "698": "TOTAL PATRIMONIO NETO",
        },
    )
    accepted, _, result = fs.clean_year(2014)
    fila = accepted.filter(pl.col("expediente") == 60)
    assert fila["activo"][0] == Decimal("900.000000")
    assert fila["pasivo"][0] == Decimal("500.000000")
    assert fila["activo_derivado"][0] is False
    assert fila["pasivo_derivado"][0] is False
    assert result.quality["balance_descuadrado"] == 0


def test_activo_se_deriva_de_corriente_y_no_corriente_cuando_falta_el_total(crudo_scvs):
    # 2014-2016: el catalogo extendido no declara un codigo de "TOTAL
    # ACTIVO", solo sus dos componentes. Se suma (identidad contable
    # aprobada) y se marca "activo_derivado" para que quede visible que no
    # es un valor reportado directamente por la fuente.
    _write_ramo(
        crudo_scvs,
        2014,
        2,
        [[2014, 50, "1790000000005", "EMPRESA", "G", "COMERCIO", "G4100", "300", "200"]],
        {"345": "TOTAL ACTIVOS CORRIENTES", "498": "TOTAL ACTIVOS NO CORRIENTES"},
    )
    accepted, _, result = fs.clean_year(2014)
    fila = accepted.filter(pl.col("expediente") == 50)
    assert fila["activo"][0] == Decimal("500.000000")
    assert fila["activo_derivado"][0] is True
    assert result.quality["homologacion"]["conceptos_derivados_de_componentes_por_ramo"]["2"] == [
        "activo"
    ]


def test_activo_no_se_deriva_si_falta_un_solo_componente(crudo_scvs):
    # Ni jerarquia ni suma: si el ramo solo declara "activo_corriente" (sin
    # su par "activo_no_corriente"), no hay suficiente evidencia para un
    # total, y sumar solo ese componente inventaria un numero incompleto.
    _write_ramo(
        crudo_scvs,
        2015,
        2,
        [[2015, 51, "1790000000006", "EMPRESA", "G", "COMERCIO", "G4100", "300"]],
        {"345": "TOTAL ACTIVOS CORRIENTES"},
    )
    accepted, _, result = fs.clean_year(2015)
    assert "activo" not in accepted.columns or accepted["activo"][0] is None
    assert (
        result.quality["homologacion"]["conceptos_derivados_de_componentes_por_ramo"].get("2", [])
        == []
    )


def test_total_patrimonio_sin_neto_se_acepta_como_variante_de_etiqueta(crudo_scvs):
    # Ramo 3, 2015: el catalogo real declara "TOTAL PATRIMONIO" (sin
    # "NETO"), distinto de "TOTAL PATRIMONIO NETO" usado en otros ramos.
    # Sin esta variante, "patrimonio" quedaba sin codigo (100% nulo) en ese
    # ramo en vez de leer el dato que si esta en el archivo.
    _write_ramo(
        crudo_scvs,
        2015,
        3,
        [[2015, 70, "1790000000008", "EMPRESA", "G", "COMERCIO", "G4100", "900", "500", "400"]],
        {"499": "TOTAL DEL  ACTIVO", "599": "TOTAL DEL PASIVO", "698": "TOTAL PATRIMONIO"},
    )
    accepted, _, result = fs.clean_year(2015)
    fila = accepted.filter(pl.col("expediente") == 70)
    assert fila["patrimonio"][0] == Decimal("400.000000")
    assert result.quality["balance_descuadrado"] == 0


def test_identidad_invalida_va_a_cuarentena_no_a_plata(crudo_scvs):
    _write_ramo(
        crudo_scvs,
        2021,
        1,
        [
            [2021, 1, "1790000000001", "VALIDA", "J", "TIC", "J6201", "100", "40", "60"],
            [2021, 0, "1790000000002", "SIN EXPEDIENTE", "J", "TIC", "J6201", "1", "1", "0"],
            [2022, 2, "1790000000003", "ANIO_NO_CORRESPONDE", "J", "TIC", "J6201", "1", "1", "0"],
        ],
        {"1": "ACTIVO", "2": "PASIVO", "3": "PATRIMONIO NETO"},
    )
    accepted, rejected, result = fs.clean_year(2021)
    assert accepted.height == 1
    assert rejected.height == 2
    assert set(rejected["rejection_reason"]) == {"identidad_invalida"}
    assert result.rows_in == 3


def test_duplicado_exacto_se_quita_pero_duplicado_distinto_se_conserva_marcado(crudo_scvs):
    fila_2022 = [2022, 5, "1790000000005", "EMPRESA", "J", "TIC", "J6201", "100", "40", "60"]
    _write_ramo(
        crudo_scvs,
        2022,
        1,
        [fila_2022, fila_2022],
        {"1": "ACTIVO", "2": "PASIVO", "3": "PATRIMONIO NETO"},
    )
    accepted, rejected, _ = fs.clean_year(2022)
    assert accepted.height == 1 and rejected.height == 1
    assert rejected["rejection_reason"][0] == "duplicado_exacto"

    fila_2023 = [2023, 5, "1790000000005", "EMPRESA", "J", "TIC", "J6201", "100", "40", "60"]
    fila_2023_distinta = [
        2023,
        5,
        "1790000000005",
        "EMPRESA",
        "J",
        "TIC",
        "J6201",
        "200",
        "40",
        "60",
    ]
    _write_ramo(
        crudo_scvs,
        2023,
        1,
        [fila_2023, fila_2023_distinta],
        {"1": "ACTIVO", "2": "PASIVO", "3": "PATRIMONIO NETO"},
    )
    accepted2, rejected2, _ = fs.clean_year(2023)
    assert accepted2.height == 2 and rejected2.height == 0
    assert accepted2["expediente_duplicado"].sum() == 2


def test_resolve_ramo_codes_normaliza_formula_de_subtotal():
    catalogo = {
        "1": "ACTIVO",
        "60": "GANANCIA (PÉRDIDA) ANTES DE 15% A TRABAJADORES E IMPUESTO A LA RENTA DE "
        "OPERACIONES CONTINUADAS --> SUBTOTAL B (A + 43 - 52)",
    }
    codes, resueltos_por_jerarquia, ambiguous = fs.resolve_ramo_codes(catalogo)
    assert codes["activo"] == "1"
    assert codes["utilidad_antes_participacion_impuestos"] == "60"
    assert resueltos_por_jerarquia == set()
    assert ambiguous == {}


def test_resolve_ramo_codes_usa_el_codigo_que_es_prefijo_de_sus_hermanos():
    # "52"="GASTOS" es prefijo numerico de "5201"/"5202"/"5203"/"5204": es el
    # total agregado verificado por jerarquia de codigos, no una eleccion
    # arbitraria entre homonimos.
    catalogo = {
        "52": "GASTOS",
        "5201": "GASTOS",
        "5202": "GASTOS",
        "5203": "GASTOS FINANCIEROS",
    }
    codes, resueltos_por_jerarquia, ambiguous = fs.resolve_ramo_codes(catalogo)
    assert codes["gastos"] == "52"
    assert resueltos_por_jerarquia == {"gastos"}
    assert ambiguous == {}


def test_resolve_ramo_codes_par_ventas_solo_por_codigo_exacto_moderno():
    # Moderno: el codigo exacto de "_ventas" (5020201) existe tal cual en
    # financials.CUENTAS, asi que se resuelve por coincidencia exacta y el
    # codigo base (5020101) se resuelve por eliminacion, sin comparar
    # numeros. En clasico (digitos distintos, sin ese codigo exacto) ninguno
    # de los dos se resuelve: ver test de ambiguedad sin jerarquia.
    catalogo = {
        "5020101": "SUELDOS, SALARIOS Y DEMÁS REMUNERACIONES",
        "5020201": "SUELDOS, SALARIOS Y DEMÁS REMUNERACIONES",
    }
    codes, _, ambiguous = fs.resolve_ramo_codes(catalogo)
    assert codes["sueldos_salarios_remuneraciones"] == "5020101"
    assert codes["sueldos_salarios_remuneraciones_ventas"] == "5020201"
    assert ambiguous == {}


def test_resolve_ramo_codes_par_ventas_clasico_sin_codigo_exacto_queda_ambiguo():
    catalogo = {
        "520101": "SUELDOS, SALARIOS Y DEMÁS REMUNERACIONES",
        "520201": "SUELDOS, SALARIOS Y DEMÁS REMUNERACIONES",
    }
    codes, _, ambiguous = fs.resolve_ramo_codes(catalogo)
    assert codes["sueldos_salarios_remuneraciones"] is None
    assert codes["sueldos_salarios_remuneraciones_ventas"] is None
    assert sorted(ambiguous["sueldos_salarios_remuneraciones"]) == ["520101", "520201"]


def test_resolve_ramo_codes_inventarios_ignora_homonimo_de_deterioro_en_gastos():
    # "INVENTARIOS" se repite, verificado, como nombre de una cuenta de
    # deterioro dentro de GASTOS (ej. codigo "502012202" en 2022-2025), un
    # concepto distinto del activo. Al estar ya resuelto "activo_corriente"
    # (codigo "101"), solo el candidato que desciende de el (dentro de
    # activo corriente) se acepta.
    catalogo = {
        "101": "ACTIVO CORRIENTE",
        "10103": "INVENTARIOS",
        "502012202": "INVENTARIOS",
    }
    codes, _, ambiguous = fs.resolve_ramo_codes(catalogo)
    assert codes["inventarios"] == "10103"
    assert "inventarios" not in ambiguous


def test_resolve_ramo_codes_concepto_ausente_queda_sin_codigo():
    codes, resueltos_por_jerarquia, ambiguous = fs.resolve_ramo_codes({"1": "ACTIVO"})
    assert codes["patrimonio"] is None
    assert resueltos_por_jerarquia == set()
    assert ambiguous == {}


def test_homologation_table_marca_persistencia_contra_2012_y_2018():
    catalogs = {
        (2012, "1"): {"1": "ACTIVO", "9": "CUENTA_VIEJA"},
        (2018, "1"): {"1": "ACTIVO", "9": "CUENTA_RENOMBRADA"},
        (2025, "1"): {"1": "ACTIVO"},
    }
    tabla = fs.homologation_table(catalogs)
    fila_2025 = tabla.filter((pl.col("anio") == 2025) & (pl.col("codigo") == "1"))
    assert fila_2025["codigo_y_etiqueta_en_2012"][0] and fila_2025["codigo_y_etiqueta_en_2018"][0]
    fila_2018_renombrada = tabla.filter((pl.col("anio") == 2018) & (pl.col("codigo") == "9"))
    assert fila_2018_renombrada["codigo_en_2012"][0]
    assert not fila_2018_renombrada["codigo_y_etiqueta_en_2012"][0]
