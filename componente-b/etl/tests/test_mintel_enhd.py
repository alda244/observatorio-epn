import pytest

from etl.fuentes.mintel_enhd import QUESTIONS, TYPE, aggregate


def _csv(tmp_path, rows, extra=()):
    header = [TYPE, *QUESTIONS.values(), *extra]
    lines = [";".join(header)]
    for kind, answer in rows:
        lines.append(";".join([kind, *([answer] * len(QUESTIONS)), *([""] * len(extra))]))
    path = tmp_path / "enhd.csv"
    path.write_bytes("\r\n".join(lines).encode("latin-1"))
    return path


def test_shares_use_valid_answers_and_suppress_small_groups(tmp_path):
    rows = [("Microempresarios", "Si")] * 15 + [("Microempresarios", "No")] * 5
    rows += [("Microempresarios", "")] + [("Gobierno", "Si")] * 3
    result = aggregate(_csv(tmp_path, rows))
    assert result["respuestas"] == 24
    assert result["grupos"] == {"Microempresarios": 21}
    assert result["grupos_suprimidos"] == {"Gobierno": 3}
    ia = result["por_tipo"]["Microempresarios"]["conoce_ia"]
    assert ia == {"respuestas_validas": 20, "si": 15, "proporcion": 0.75}  # el vacío no cuenta
    assert result["total"]["conoce_ia"]["respuestas_validas"] == 23  # el total incluye todo


def test_refuses_files_with_personal_columns(tmp_path):
    path = _csv(tmp_path, [("Ciudadano", "Si")] * 20, extra=("Registre su correo",))
    with pytest.raises(ValueError, match="personales"):
        aggregate(path)
