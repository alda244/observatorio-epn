from etl.fuentes.mintel_nmcis import (
    INTERNET,
    dictionary,
    internet_breaks,
    read_edition,
    summarize,
)

FIELDS = [
    ("AÑO", "Año"), ("PROVINCIA", "Provincia"), ("Código Provincia", "Código"),
    ("CANTÓN", "Cantón"), ("Código de Cantón", "Código"),
    ("E1.1", "1 ¿Estrategia? (texto)"), ("I2.1", "2 ¿Infraestructura? (texto)"),
    ("V5.2", "3 ¿Evaluación? (texto)"), (INTERNET, "Hogares con internet (porcentaje)"),
]  # fmt: skip


def _edition(tmp_path, rows, name="da.csv", delimiter=";"):
    header = delimiter.join(code for code, _ in FIELDS)
    lines = [header, *(delimiter.join(r) for r in rows), delimiter * (len(FIELDS) - 1)]
    path = tmp_path / name
    path.write_bytes("\n".join(lines).encode("latin-1"))
    return read_edition(path, FIELDS)


def test_dictionary_reads_fields_in_file_order(tmp_path):
    path = tmp_path / "dd.csv"
    lines = ["Institución;MINTEL", "Nombre del campo;Descripción del campo",
             "AÑO;Año", "E1.1;1 ¿Estrategia? (texto)"]  # fmt: skip
    path.write_text("\n".join(lines), encoding="latin-1")
    assert dictionary(path) == [("AÑO", "Año"), ("E1.1", "1 ¿Estrategia? (texto)")]


def test_answers_missing_values_and_padding_rows(tmp_path):
    edition = _edition(tmp_path, [
        ["2022", "AZUAY", "1", "Cuenca", "101", "SI", "NO", "N/D", "80,49%"],
        ["2022", "AZUAY", "1", "Girón", "102", "Si", "#N/A", "", "37,12%"],
        ["2022", "PICHINCHA", "17", "Quito", "1701", "N/D", "N/D", "N/D", "N/D"],
    ])  # fmt: skip
    assert edition["filas_descartadas"] == 1  # fila de relleno sin año
    cuenca, giron, quito = edition["gad"]
    assert cuenca["codigo_canton"] == "0101" and cuenca["provincia"] == "Azuay"
    assert cuenca["respuestas"] == {"E1.1": True, "I2.1": False}
    assert cuenca["internet_hogares"] == 0.8049 and quito["internet_hogares"] is None
    summary = summarize(edition)
    assert summary["gad_con_respuesta"] == 2  # Quito no responde nada
    first = summary["por_pregunta"][0]
    assert (first["gad_si"], first["gad_no"], first["gad_sin_respuesta"]) == (2, 0, 1)
    assert summary["por_nivel"][2] == {"si": 0, "no": 1, "proporcion_si": 0.0}
    assert summary["por_dimension"]["Evaluación"]["proporcion_si"] is None
    assert summary["tasa_respuesta"] == round(3 / 9, 4)
    assert summary["internet_hogares"]["mediana_por_provincia"] == {"Azuay": 0.588}


def test_names_from_2024_layout_and_break_detection(tmp_path):
    # 2024–2025 publican «Cantón» y «Provincia - CANTÓN» en lugar de código y nombre.
    old = _edition(tmp_path, [["2020", "AZUAY", "1", "Cuenca", "101", "SI", "SI", "SI", "27,76%"]],
                   name="a.csv")  # fmt: skip
    new = _edition(tmp_path, [["2024", "AZUAY", "CUENCA", "AZUAY - CUENCA", "0101", "SI", "SI",
                               "SI", "82.89%"]], name="b.csv", delimiter=",")  # fmt: skip
    assert new["gad"][0]["canton"] == "Cuenca" and new["gad"][0]["internet_hogares"] == 0.8289
    breaks = internet_breaks({2020: old, 2024: new})
    assert breaks == [
        {
            "desde": 2020,
            "hasta": 2024,
            "cantones_comparados": 1,
            "cambios_mayores_al_umbral": 1,
            "mediana_cambio_absoluto": 0.5513,
        }
    ]


def test_non_binary_answers_are_counted_as_invalid(tmp_path):
    edition = _edition(tmp_path, [["2020", "AZUAY", "1", "Cuenca", "101", "0,00%", "SI", "37",
                                   "120%"]])  # fmt: skip
    record = edition["gad"][0]
    assert record["respuestas"] == {"I2.1": True} and record["no_validas"] == 2
    assert record["internet_hogares"] is None  # porcentaje fuera de 0–100
