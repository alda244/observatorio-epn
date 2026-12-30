import pytest

from etl.fuentes.sri_digital_registries import (
    OTHER,
    build,
    category,
    designations,
    normalized_name,
)

PROVIDERS = (
    "PROVEEDOR|DESCRIPCIÓN|REFERENCIA|MARCA SERVICIOS COMISIÓN|DOMICILIADO O EP|REGISTRADO SRI|"
    "FECHA DE REGISTRO |FECHA FIN DE REGISTRO;\n"
    "NETFLIX|Contenidos audiovisuales por streaming|1|||||;\n"
    "Netflix|Contenidos audiovisuales por streaming|1|||||;\n"
    "UBER|Plataforma tecnológica que provee servicios de transporte|1|||SI|45047|;\n"
    "ACME|Servicio sin palabras clave|1||SI|||;\n"
)


def _write(folder, name, text):
    (folder / name).write_bytes(text.encode("latin-1"))


def test_categories_match_word_starts_and_first_rule_wins():
    assert category("Herramienta en línea que provee información y análisis") != "Educación"
    assert category("Plataforma para descargar recursos gráficos") != "Educación"
    assert category("Apuestas deportivas en línea") == "Apuestas y juegos de azar"
    assert category("Servicio de videojuegos en línea") == "Videojuegos"
    assert category("Servicio desconocido") == OTHER
    assert normalized_name("NEtflix ") == normalized_name("netflix") == "netflix"


def test_build_counts_spellings_once_and_converts_excel_dates(tmp_path):
    _write(tmp_path, "SRI_Prestadores_Servicios_Digitales.csv", PROVIDERS)
    _write(tmp_path, "SRI_MERCADOSENLINEA.csv",
           "NÚMERO DE RUC;RAZÓN SOCIAL;MERCADO EN LÍNEA;FECHA DESDE\n"
           "1793010105001;RAPPIEC S.A. ;SI;01/04/2022\n"
           "1793010105001;OTRA S.A.;SI;20/08/2026\n")  # fmt: skip
    _write(tmp_path, "SRI_AGREGADORESPAGO.csv",
           "NÚMERO DE RUC;RAZÓN SOCIAL;AGREGADOR DE PAGO;FECHA DESDE\n"
           '1793206667001;"APPDEUNA S.A.\t";SI;1/12/2025\n')  # fmt: skip
    result = build(tmp_path)
    providers = result["prestadores_servicios_digitales"]
    assert providers["entradas"] == 4 and providers["prestadores_distintos"] == 3
    assert providers["registrados_en_sri"] == 1
    assert providers["fechas_registro_sri"] == ["2023-05-01"]
    assert providers["domiciliados_o_establecimiento_permanente"] == 1
    audiovisual = next(c for c in providers["por_categoria"] if c["categoria"].startswith("Audio"))
    assert audiovisual == {"categoria": "Audiovisual y música", "entradas": 2, "prestadores": 1}
    markets = result["mercados_en_linea"]
    assert markets["ruc_repetidos_con_otra_razon_social"] == ["1793010105001"]
    assert markets["por_anio_de_inicio"] == {"2022": 1, "2026": 1}
    assert result["agregadores_de_pago"]["registro"][0]["razon_social"] == "APPDEUNA S.A."


def test_refuses_natural_person_ruc(tmp_path):
    _write(tmp_path, "m.csv", "RUC;RAZÓN;MARCA;DESDE\n1712345678001;PERSONA;SI;01/01/2024\n")
    with pytest.raises(ValueError, match="persona natural"):
        designations(tmp_path / "m.csv")
