import zipfile

import pytest

from etl.fuentes.enemdu_tic import estimate_year, join_method, ratio, units

PERSON = "area;ciudad;conglomerado;panelm;vivienda;hogar;p02;p03;p04;pt01a;pt1a;pt2a;pt3c01;pt3c02;pt3c03;fexp;estrato;upm;id_hogar"  # noqa: E501
HOME = "area;ciudad;conglomerado;panelm;vivienda;hogar;vi20;eqt19a011;eqt19a012;id_hogar"


def _package(tmp_path, scientific=False):
    people = [
        # urbano, Pichincha: jefe con internet y celular inteligente
        "1;170150;1;1;1;1;1;40;1;1;1;1;2;2;2;100,5;10;A;H1",
        "1;170150;1;1;1;1;2;10;3;2;2;1;2;2;2;100,5;10;A;H1",
        # rural, Azuay: jefe sin internet; persona de 20 años con analfabetismo digital
        "2;10150;2;1;1;1;2;60;1;2;2;2;2;2;2;50;20;B;H2",
        "2;10150;2;1;1;1;1;20;3;2;2;2;2;2;2;50;20;C;H2",
        "1;170150;3;1;1;1;1;30;1;1;2;1;1;2;2;80;10;D;H3",
    ]
    homes = ["1;170150;1;1;1;1;1;1;2;H1", "2;10150;2;1;1;1;2;2;2;H2", "1;170150;3;1;1;1;1;2;1;H3"]
    if scientific:
        homes = [h.rsplit(";", 1)[0] + ";1,7E+16" for h in homes]
    path = tmp_path / "2_BDD_DATOS_ABIERTOS_ENEMDU_TICS_2023_07_CSV.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("enemdu_persona_tics.csv", "\n".join([PERSON, *people]))
        archive.writestr("enemdu_vivienda_hogar_tics.csv", "\n".join([HOME, *homes]))
    return path


def test_indicators_follow_the_official_syntax_and_weights(tmp_path):
    rows = units(_package(tmp_path))
    internet = ratio(rows, "hogares_internet")
    assert internet["valor"] == pytest.approx((100.5 + 80) / (100.5 + 50 + 80), abs=1e-6)
    assert internet["n_muestra"] == 3 and internet["error_estandar"] > 0
    equipment = ratio(rows, "equipamiento_hogar")
    assert equipment["valor"] == pytest.approx((100.5 + 80) / 230.5, abs=1e-6)
    illiterate = ratio(rows, "analfabetismo_digital")  # solo 15 a 49 años
    assert illiterate["n_muestra"] == 3 and illiterate["valor"] == pytest.approx(
        50 / 230.5, abs=1e-6
    )
    smart = ratio(rows, "telefono_inteligente", lambda u: u["area"] == "Urbana")
    assert smart["valor"] == pytest.approx(100.5 / (100.5 * 2 + 80), abs=1e-6)


def test_scientific_notation_ids_fall_back_to_the_composite_key(tmp_path):
    plain = estimate_year(_package(tmp_path))
    path = _package(tmp_path, scientific=True)
    assert join_method(path).startswith("clave compuesta")
    fallback = estimate_year(path)
    key = ("hogares_internet", "nacional", "Total")
    assert (
        fallback["indicadores"][key[0]][key[1]][key[2]]["valor"]
        == (plain["indicadores"][key[0]][key[1]][key[2]]["valor"])
    )
    assert set(plain["indicadores"]["personas_internet"]["provincia"]) == {"Azuay", "Pichincha"}


def test_ict_specialists_use_isco_codes_among_employed_people(tmp_path):
    from etl.fuentes.enemdu_tic import estimate_ict, ict_units

    header = "area;ciudad;p02;fexp;estrato;upm;empleo;p41"
    people = [
        "1;170150;1;100;10;A;1;2512",  # desarrollador de software: núcleo
        "1;170150;2;100;10;A;1;3511",  # técnica de soporte TIC: núcleo
        "1;170150;1;100;10;B;1;2153",  # ingeniero de telecomunicaciones: solo amplia
        "2;10150;2;200;20;C;1;6112",  # agricultora
        "2;10150;1;300;20;D;0;2512",  # no ocupado: fuera del denominador
    ]
    path = tmp_path / "enemdu.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("enemdu_persona_tics.csv", "\n".join([header, *people]))
    assert len(ict_units(path)) == 4
    result = estimate_ict(path)
    total = result["indicadores"]["especialistas_tic"]["nacional"]["Total"]
    assert total["valor"] == pytest.approx(200 / 500) and total["numerador_expandido"] == 200
    broad = result["indicadores"]["especialistas_tic_amplio"]["nacional"]["Total"]
    assert broad["valor"] == pytest.approx(300 / 500)
    women = result["indicadores"]["mujeres_especialistas_tic"]["nacional"]["Total"]
    assert women["valor"] == pytest.approx(0.5) and result["especialistas_en_muestra"] == 2


def test_talent_indicators_apply_publication_rule_and_weighted_median(tmp_path):
    from etl.fuentes.enemdu_tic import estimate_talent, publication, weighted_median

    header = "area;ciudad;p02;p03;fexp;estrato;upm;empleo;p41;p10a;secemp;ingrl"
    people = [f"1;170150;{1 + i % 2};{25 + i};10;1{i % 4};U{i};1;2512;9;1;{1000 + i}"
              for i in range(40)]  # fmt: skip
    people += [f"1;170150;2;40;10;1{i % 4};V{i};1;5223;6;2;400" for i in range(40)]
    people += ["1;170150;1;50;10;10;W;1;5223;6;2;999999"]  # ingreso no informado: excluido
    path = tmp_path / "enemdu.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("enemdu_persona_tics.csv", "\n".join([header, *people]))
    result = estimate_talent(path)
    income = result["indicadores"]["ingreso_laboral_medio"]
    assert income["Especialistas TIC"]["valor"] == pytest.approx(1019.5)
    assert income["Resto de ocupados"]["n_muestra"] == 40  # 999999 fuera
    assert result["indicadores"]["educacion_superior"]["Especialistas TIC"]["valor"] == 1.0
    assert result["indicadores"]["sector_informal"]["Resto de ocupados"]["valor"] == 1.0
    assert publication({"n_muestra": 20, "cv": 0.05}) == "no_publicable"
    assert publication({"n_muestra": 50, "cv": 0.2}) == "referencial"
    assert weighted_median([(10, 1), (20, 1), (1000, 1)]) == 20
