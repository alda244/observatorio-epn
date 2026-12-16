import pyarrow as pa
import pyarrow.parquet as pq

from api.routers import registros


def test_company_records_reads_only_the_requested_expediente(tmp_path, monkeypatch):
    data_root = tmp_path / "datos"
    folder = data_root / "plata/historico/sri"
    folder.mkdir(parents=True)
    table = pa.table({"expediente": [10, 20], "ruc": ["1790000000001", "1790000000002"]})
    pq.write_table(
        table.replace_schema_metadata(
            {b"observatorio.provenance": b'{"scope":"catastro_nacional_cohorte"}'}
        ),
        folder / "cohorte.parquet",
    )
    manifest = data_root / "crudo/MANIFEST.csv"
    monkeypatch.setattr(registros, "ranking_manifest", lambda: manifest)

    result = registros.company_records(20, "sri")

    assert result["cobertura"] == "catastro_nacional_cohorte"
    assert [row["ruc"] for row in result["datos"]] == ["1790000000002"]
