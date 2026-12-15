from decimal import Decimal
from zipfile import ZIP_DEFLATED, ZipFile

from etl.fuentes.registro_empresarial import LICENSE, sercop_rows, sri_rows


def test_sri_rows_filters_societies_and_matches_reference_ruc(tmp_path):
    path = tmp_path / "SRI_RUC_Test.zip"
    content = (
        "NUMERO_RUC|TIPO_CONTRIBUYENTE|NUMERO_ESTABLECIMIENTO|DESCRIPCION_PROVINCIA_EST|"
        "ESTADO_ESTABLECIMIENTO|CODIGO_CIIU|ESTADO_CONTRIBUYENTE\n"
        "1790000000001|SOCIEDAD|001|PICHINCHA|ABIERTO|C10|ACTIVO\n"
        "1790000000002|PERSONA NATURAL|001|PICHINCHA|ABIERTO|A01|ACTIVO\n"
    )
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("SRI_RUC_Test.csv", content)

    rows = list(sri_rows(path, {"1790000000001": 42, "1790000000002": 43}))

    assert rows == [
        {
            "expediente": 42,
            "ruc": "1790000000001",
            "establecimiento": "001",
            "provincia": "PICHINCHA",
            "estado": "ABIERTO",
            "ciiu": "C10",
            "estado_contribuyente": "ACTIVO",
        }
    ]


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
