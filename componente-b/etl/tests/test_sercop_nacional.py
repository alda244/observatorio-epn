import zipfile
from decimal import Decimal

from etl.fuentes.registro_empresarial import LICENSE
from etl.fuentes.sercop_nacional import package_aggregate


def _package(tmp_path):
    tables = {
        "metadata": "License,Version,PublishedDate\n" + f"{LICENSE},1.1,2026-01-01\n",
        "releases": "ocid,id,date\nA,A-1,2024-01-01\nA,A-2,2024-03-01\nB,B-1,2024-02-01\n",
        "tender": "ocid,release_id,procurementMethod,mainProcurementCategory,value_amount,"
        "value_currency\nA,A-1,open,goods,999,USD\nA,A-2,open,goods,100,USD\n"
        "B,B-1,direct,services,50,EUR\n",
        "suppliers": "ocid,release_id,award_id,id,name\nA,A-2,X,EC-RUC-1790000000001-7,P1\n"
        "A,A-2,X,EC-RUC-0990000000001,P2\nA,A-1,OLD,EC-RUC-1111111111001,P3\n"
        "B,B-1,Y,EC-RUC-1790000000001,P1\n",
        "awards": "ocid,release_id,id,status,amount,currency,correctedValue_amount,"
        "correctedValue_currency\nA,A-2,X,active,90,USD,80,USD\nA,A-1,OLD,active,5,USD,,\n"
        "B,B-1,Y,active,40,USD,,\n",
        "contracts": "ocid,release_id,id,awardID,amount,currency\nA,A-2,C1,X,70,USD\n"
        "B,B-1,C2,Y,40000,USD\n",
    }
    path = tmp_path / "releases_2024.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for table, text in tables.items():
            archive.writestr(f"{table}_2024.csv", text)
    return path


def test_latest_version_awards_contracts_suppliers_and_atypical_contracts(tmp_path):
    result = package_aggregate(_package(tmp_path))
    assert result["procesos"] == 2 and result["versiones_historicas_descartadas"] == 1
    assert result["proveedores_distintos"] == 2  # P3 solo está en la versión antigua
    rows = {(r["metodo"], r["categoria"]): r for r in result["filas"]}
    open_goods = rows[("open", "goods")]
    assert open_goods["valor_referencial_usd"] == "100"  # versión más reciente
    assert open_goods["monto_adjudicado_usd"] == "80"  # valor corregido
    assert open_goods["adjudicaciones"] == 1 and open_goods["adjudicaciones_multiproveedor"] == 1
    direct = rows[("direct", "services")]
    assert direct["valor_referencial_usd"] == "0"  # EUR no se suma como USD
    assert direct["contratos_atipicos"] == 1
    assert Decimal(direct["monto_contratado_atipico_usd"]) == Decimal(40000)


def test_atypical_diagnosis_describes_without_correcting():

    from etl.fuentes.sercop_nacional import atypical_diagnosis

    cases = [
        ("ocds-a", Decimal("325941.26"), Decimal("43024246320.00"), Decimal("325941.26")),
        ("ocds-b", Decimal("1000.00"), Decimal("100000.00"), Decimal("100000.00")),
        ("ocds-c", Decimal("1000.00"), Decimal("12345.67"), None),
    ]
    result = atypical_diagnosis(cases)
    assert result["contratos"] == 3 and result["monto_usd"] == "43024358665.67"
    assert result["razon_cercana_a_potencia_de_diez"] == 1  # solo b (×100)
    assert result["razon_entera"] == 2  # a (×132000) y b
    assert result["mayor_monto_sobre_valor_referencial"] == 1  # a; b iguala su referencial
    assert result["principales"][0] == {
        "ocid": "ocds-a", "adjudicado_usd": "325941.26", "contratado_usd": "43024246320.00",
        "valor_referencial_usd": "325941.26", "razon": "132000.00",
    }  # fmt: skip
