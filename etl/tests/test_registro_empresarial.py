from decimal import Decimal
from zipfile import ZIP_DEFLATED, ZipFile

from etl.fuentes.registro_empresarial import (
    LICENSE,
    sercop_csv_rows,
    sercop_rows,
    sri_rows,
)


def test_sri_rows_filters_societies_and_matches_reference_ruc(tmp_path):
    path = tmp_path / "SRI_RUC_Test.zip"
    content = (
        "NUMERO_RUC|TIPO_CONTRIBUYENTE|NUMERO_ESTABLECIMIENTO|DESCRIPCION_PROVINCIA_EST|"
        "ESTADO_ESTABLECIMIENTO|CODIGO_CIIU|ESTADO_CONTRIBUYENTE|RAZON_SOCIAL|"
        "NOMBRE_FANTASIA_COMERCIAL|DESCRIPCION_CANTON_EST|DESCRIPCION_PARROQUIA_EST|"
        "ACTIVIDAD_ECONOMICA|CLASE_CONTRIBUYENTE|FECHA_INICIO_ACTIVIDADES|FECHA_ACTUALIZACION|"
        "OBLIGADO|AGENTE_RETENCION|ESPECIAL\n"
        "1790000000001|SOCIEDAD|001|PICHINCHA|ABIERTO|C10|ACTIVO|EMPRESA SA|MARCA|"
        "QUITO|CENTRO|FABRICACION|ESPECIAL|"
        "2000-01-01|2025-01-01|SI|SI|SI\n"
        "1790000000002|PERSONA NATURAL|001|PICHINCHA|ABIERTO|A01|ACTIVO|PERSONA|"
        "PERSONA|QUITO|CENTRO|VENTA|NORMAL|"
        "2000-01-01|2025-01-01|SI|SI|NO\n"
    )
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("SRI_RUC_Test.csv", content)

    rows = list(sri_rows(path, {"1790000000001": 42, "1790000000002": 43}))

    assert rows == [
        {
            "expediente": 42,
            "ruc": "1790000000001",
            "razon_social": "EMPRESA SA",
            "establecimiento": "001",
            "nombre_comercial": "MARCA",
            "canton": "QUITO",
            "parroquia": "CENTRO",
            "provincia": "PICHINCHA",
            "estado": "ABIERTO",
            "ciiu": "C10",
            "actividad_economica": "FABRICACION",
            "estado_contribuyente": "ACTIVO",
            "clase_contribuyente": "ESPECIAL",
            "fecha_inicio_actividades": "2000-01-01",
            "fecha_actualizacion": "2025-01-01",
            "obligado_contabilidad": "SI",
            "agente_retencion": "SI",
            "contribuyente_especial": "SI",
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


def test_sercop_csv_rows_joins_official_flat_tables_and_keeps_contract(tmp_path):
    path = tmp_path / "releases_2025.zip"
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(
            "metadata_2025.csv",
            '"Version","License"\n"1.1","' + LICENSE + '"\n',
        )
        archive.writestr(
            "suppliers_2025.csv",
            "ocid,release_id,award_id,id,name\n"
            "ocds-test,release-1,award-1,EC-RUC-1790000000001-01234,Proveedor\n",
        )
        archive.writestr(
            "releases_2025.csv",
            "ocid,id,date,buyer_id,buyer_name\n"
            "ocds-test,release-1,2025-02-01T00:00:00Z,EC-RUC-1760000000001,Entidad\n",
        )
        archive.writestr(
            "awards_2025.csv",
            "ocid,release_id,id,date,status,amount,currency,correctedValue_amount,"
            "correctedValue_currency\n"
            "ocds-test,release-1,award-1,2025-01-30,active,125.50,USD,,\n",
        )
        archive.writestr(
            "contracts_2025.csv",
            "ocid,release_id,id,awardID,dateSigned,contractPeriod_startDate,"
            "contractPeriod_endDate,amount,currency,title,status\n"
            "ocds-test,release-1,contract-1,award-1,2025-02-03,2025-02-01,2025-12-31,"
            "125.50,USD,Servicios,active\n"
            "ocds-test,release-1,contract-2,award-1,2025-02-03,2025-02-01,2025-12-31,"
            "50.00,USD,Servicios adicionales,active\n",
        )

    rows = list(sercop_csv_rows(path, {"1790000000001": 42}))

    assert len(rows) == 1
    assert rows[0]["expediente"] == 42
    assert rows[0]["proveedor"] == "Proveedor"
    assert rows[0]["comprador_ruc"] == "EC-RUC-1760000000001"
    assert rows[0]["entidad_contratante"] == "Entidad"
    assert rows[0]["monto_usd"] == Decimal("125.50")
    assert rows[0]["fecha_firma_contrato"] == "2025-02-03"
    assert rows[0]["contrato_id"] == "contract-1"
    assert [contract["id"] for contract in rows[0]["contratos"]] == [
        "contract-1",
        "contract-2",
    ]


def test_sercop_csv_rows_excludes_shared_award_amount(tmp_path):
    path = tmp_path / "releases_2025.zip"
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("metadata_2025.csv", f'"Version","License"\n"1.1","{LICENSE}"\n')
        archive.writestr(
            "suppliers_2025.csv",
            "ocid,release_id,award_id,id,name\n"
            "ocds-test,release-1,award-1,EC-RUC-1790000000001,Proveedor\n"
            "ocds-test,release-1,award-1,EC-RUC-1790000000002,Otro\n",
        )
        archive.writestr("releases_2025.csv", "ocid,id,date,buyer_id,buyer_name\n")
        archive.writestr("awards_2025.csv", "ocid,release_id,id,date,status,amount,currency\n")
        archive.writestr("contracts_2025.csv", "ocid,release_id,awardID,dateSigned,amount\n")

    assert list(sercop_csv_rows(path, {"1790000000001": 42})) == []
