import gzip

from etl.fuentes.domain_index import (
    company_domains,
    label,
    match_candidates,
    name_keys,
    source_rows,
)


def test_name_keys_drop_corporate_words_and_short_labels():
    assert {"plasticaucho"} <= name_keys("PLASTICAUCHO INDUSTRIAL S.A.")
    assert name_keys("S.A. CIA. LTDA.") == set()
    assert "abc" not in name_keys("ABC S.A.")  # menos de 5 caracteres: no se propone
    assert label("tienda.acme.com.ec") == "acme" and label("acme.ec") == "acme"


def test_matching_requires_an_exact_label_and_drops_keys_shared_by_many(tmp_path):
    path = tmp_path / "d.tsv.gz"
    with gzip.open(path, "wt") as out:
        out.write("1\tec.com.danec\t1\n2\tec.gob.sri\t1\n3\tec.comercial\t1\n")
    hosts = company_domains(path)
    assert hosts == {"danec.com.ec", "comercial.ec"}  # sin .gob.ec
    companies = [{"ruc_referencia": "1", "nombre": "INDUSTRIAL DANEC SA"},
                 {"ruc_referencia": "2", "nombre": "DANECSITO CIA LTDA"}]  # fmt: skip
    matches = match_candidates(companies, hosts | {"danecsito.ec"})
    assert matches == {"1": {"danec.com.ec": "danec"}, "2": {"danecsito.ec": "danecsito"}}
    many = [{"ruc_referencia": str(i), "nombre": "ANDINA SERVICIOS"} for i in range(5)]
    assert match_candidates(many, {"andina.ec"}) == {}  # clave de 5 empresas: poco distintiva
    rows = source_rows([{"expediente": "9", "ruc_referencia": "1"},
                        {"expediente": "8", "ruc_referencia": "2"}], matches, "grafo")  # fmt: skip
    assert rows[0]["revision"] == "candidato_por_nombre"
    assert rows[0]["web_declarada"] == "https://danec.com.ec/"
