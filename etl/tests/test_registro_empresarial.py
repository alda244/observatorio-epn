from decimal import Decimal

from etl.fuentes.registro_empresarial import LICENSE, sercop_rows


def test_sercop_rows_matches_ruc_and_keeps_single_supplier_awards():
    package = {
        "license": LICENSE,
        "version": "1.1",
        "releases": [
            {
                "ocid": "ocds-test-001",
                "parties": [{"id": "EC-RUC-1790000000001", "roles": ["supplier"]}],
                "awards": [
                    {
                        "id": "award-1",
                        "date": "2025-01-01T00:00:00Z",
                        "status": "active",
                        "suppliers": [{"id": "EC-RUC-1790000000001"}],
                        "value": {"currency": "USD", "amount": 125.5},
                    },
                    {
                        "id": "award-2",
                        "suppliers": [
                            {"id": "EC-RUC-1790000000001"},
                            {"id": "EC-RUC-1790000000002"},
                        ],
                        "value": {"currency": "USD", "amount": 300},
                    },
                ],
            }
        ],
    }

    rows = list(sercop_rows(package, {"1790000000001": 42}))

    assert len(rows) == 1
    assert rows[0]["expediente"] == 42
    assert rows[0]["monto_usd"] == Decimal("125.5")


def test_sercop_rows_rejects_unverified_license():
    try:
        list(sercop_rows({"license": "unknown", "version": "1.1", "releases": []}, {}))
    except ValueError as error:
        assert "licencia" in str(error)
    else:
        raise AssertionError("Se aceptó una licencia no verificada")
