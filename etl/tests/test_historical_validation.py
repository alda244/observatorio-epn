import polars as pl

from etl.pipeline.historical import financial_statements as fs
from etl.pipeline.historical.validation import source_samples


def test_bronze_sample_detects_loss_even_when_alias_is_unchanged(tmp_path):
    source = tmp_path / "balances_2025_1.txt"
    source.write_bytes(b"CUENTA_1\tCUENTA_10103\n100,01\t9,123456\n")
    scan = pl.DataFrame(
        {
            "ramo": ["1"],
            "source_row": [2],
            "expediente": [8],
            "balance_descuadrado": [False],
            "raw_cuenta_1": ["100,01"],
            "raw_cuenta_10103": ["9,123456"],
        }
    ).lazy()
    edition = fs.Edition(2025, None, (source,), ())
    assert source_samples(scan, edition)[0]["raw_differences"] == []
    corrupted = scan.with_columns(pl.lit("9,12").alias("raw_cuenta_10103"))
    assert source_samples(corrupted, edition)[0]["raw_differences"] == ["CUENTA_10103"]
