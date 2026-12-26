from etl.procesamiento.composite_index import build, normalize


def test_normalization_inverts_negative_indicators_and_excludes_incomplete_units():
    units = {"A": {"x": 10, "y": 1}, "B": {"x": 20, "y": 3}, "C": {"x": 15}}
    norm = normalize(units, {"y"})
    assert set(norm) == {"A", "B"}  # C no tiene «y»: no se imputa
    assert norm["A"] == {"x": 0.0, "y": 1.0} and norm["B"] == {"x": 1.0, "y": 0.0}


def test_build_reports_schemes_rank_correlation_and_rank_bands():
    units = {f"P{i}": {"a": i, "b": i * 2, "c": 10 - i} for i in range(6)}
    result = build(units, {"a": "Acceso", "b": "Uso", "c": "Habilidades"}, frozenset({"c"}),
                   draws=200)  # fmt: skip
    top = result["unidades"][0]
    assert top["unidad"] == "P5" and top["banda_de_rango_90"] == [1, 1]  # domina en todo
    assert set(result["correlacion_de_rangos"].values()) == {1.0}
    assert result["varianza_primer_componente"] > 0.9
