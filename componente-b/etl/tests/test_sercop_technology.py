import io
import json
import zipfile
from collections import Counter
from decimal import Decimal

from etl.fuentes.sercop_technology import (
    _check_atypical,
    classify,
    objects,
    process_package,
    summarize,
    validation_sample,
)


def _item(code, description, quantity=1):
    return {"classification": {"id": code, "scheme": "CPC"}, "description": description,
            "quantity": quantity}  # fmt: skip


def _release(ocid, items, description, award=1000, contract=1000, suppliers=("EC-RUC-1",)):
    return {
        "ocid": ocid, "date": "2024-03-01T00:00:00-05:00", "buyer": {"name": "ENTIDAD"},
        "tender": {"title": ocid, "description": description, "items": items},
        "awards": [{"id": "a1", "value": {"amount": award, "currency": "USD"},
                    "suppliers": [{"id": s} for s in suppliers]}],
        "contracts": [{"awardID": "a1", "value": {"amount": contract, "currency": "USD"}}],
    }  # fmt: skip


def test_cpc_majority_flags_and_text_only_candidates():
    laptop = classify(_release("p1", [_item("452200011", "COMPUTADOR PORTATIL")],
                               "Adquisición de laptops y licencias antivirus"))  # fmt: skip
    assert laptop["categoria"] == "Equipos informáticos" and laptop["grupo"] == "Hardware"
    assert laptop["alcance"] == "principal" and laptop["banderas"] == ["ciberseguridad"]
    works = classify(
        _release(
            "p2",
            [_item("542510011", "OBRA"), _item("542510012", "OBRA"), _item("452900027", "SWITCH")],
            "Construcción de escuela",
        )
    )
    assert works["alcance"] == "componente" and works["revisar"] is False
    candidate = classify(_release("p3", [_item("871410011", "MANTENIMIENTO VEHICULO")],
                                  "Servicio de correo en la nube"))  # fmt: skip
    assert candidate["candidato_solo_texto"] and candidate["alcance"] is None
    assert classify(_release("p4", [_item("232100011", "ARROZ")], "Alimentos")) is None


def test_intangible_code_requires_software_words():
    generic = _release("p5", [_item("512900011", "OTROS BIENES INTANGIBLES")], "Derechos")
    assert classify(generic) is None
    software = _release("p6", [_item("512900012", "SOFTWARE ERP")], "Sistema financiero")
    assert classify(software)["categoria"] == "Software y licencias"


def test_atypical_contract_equal_to_award_times_quantity():
    release = _release("p7", [_item("452200011", "COMPUTADOR", quantity=350000)], "Laptops",
                       award="100737", contract="35257950000")  # fmt: skip
    record = classify(release)
    assert record["contrato_atipico"] and record["atipico_por_cantidad"]
    counter = Counter()
    _check_atypical(release, counter)
    assert counter == {"contratos": 1, "adjudicacion_por_cantidad": 1}


def test_stream_reader_handles_several_objects_per_line_and_package_totals(tmp_path):
    packages = [{"releases": [_release("p1", [_item("452200011", "PC")], "PC")]},
                {"releases": [_release("p2", [_item("232100011", "ARROZ")], "Arroz")]},
                {"license": "sin releases"}]  # fmt: skip
    text = "[\n" + json.dumps(packages[0]) + "," + json.dumps(packages[1]) + ",\n"
    text += json.dumps(packages[2]) + "\n]"
    assert len(list(objects(io.StringIO(text), chunk=17))) == 3
    path = tmp_path / "releases_2024.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("releases_2024.json", text)
    package = process_package(path)
    assert package["procesos"] == 2 and len(package["registros"]) == 1
    year = summarize([package])["anios"][0]
    assert year["procesos_tecnologicos"] == 1 and year["participacion_procesos"] == 0.5
    assert Decimal(year["monto_adjudicado_usd"]) == 1000
    assert year["participacion_10_mayores"] == 1.0 and year["proveedores_distintos"] == 1


def test_validation_sample_leaves_human_labels_empty():
    records = [classify(_release(f"p{i}", [_item("452200011", "PC")], "PC")) | {"anio": 2024}
               for i in range(40)]  # fmt: skip
    sample = validation_sample(records, per_stratum=10)
    assert len(sample) == 10 and {r["estrato"] for r in sample} == {"grupo:Hardware"}
    assert all(r["es_tecnologico_humano"] == "" and r["revisor"] == "" for r in sample)
    assert sample == validation_sample(records, per_stratum=10)  # semilla fija


def test_market_structure_counts_competition_and_names_only_companies():
    from etl.fuentes.sercop_technology import market_structure

    base = _release("p1", [_item("452200011", "PC")], "PC", award=900,
                    suppliers=("EC-RUC-1790000000001", "EC-RUC-1712345678001"))  # fmt: skip
    base["parties"] = [
        {"id": "EC-RUC-1790000000001", "name": "EMPRESA S.A.", "roles": ["supplier", "tenderer"]},
        {"id": "EC-RUC-1712345678001", "name": "PERSONA NATURAL", "roles": ["supplier"]},
        {"id": "EC-RUC-1760000000001", "name": "MUNICIPIO", "roles": ["buyer"],
         "address": {"region": "pichincha"}},
    ]  # fmt: skip
    record = classify(base) | {"anio": 2024}
    assert record["oferentes"] == 1 and record["region_comprador"] == "PICHINCHA"
    assert record["proveedores_sociedades"] == {"1790000000001": "EMPRESA S.A."}
    result = market_structure([record])
    year = result["por_anio"][2024]
    assert year["un_solo_oferente"] == 1.0 and year["hhi_proveedores"] == 0.5
    names = [r["proveedor"] for r in result["proveedores_principales"]["filas"]]
    assert names == ["EMPRESA S.A."]  # la persona natural no se nombra
