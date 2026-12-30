from zipfile import ZipFile

from etl.fuentes.regulatory import eps_counts, internet_counts


def test_ambiguous_internet_columns_are_excluded(tmp_path):
    path = tmp_path / "internet.csv"
    path.write_text(
        '"""fecha"",""Internet Móvil"""\nmarzo,1,2,3\njunio,1,2,3,4\n', encoding="latin1"
    )
    summary = internet_counts(path)
    assert summary["periodos_excluidos_por_formato"] == ["junio"]
    assert summary["datos"] == [dict(periodo="marzo", cuentas_moviles=1, cuentas_fijas=2)]


def test_eps_counts_once_per_month_without_disclosing_ruc(tmp_path):
    path = tmp_path / "org.zip"
    header = ["FECHA CORTE", *(["campo"] * 12), "ORG.RUC"]
    ruc = "0123456789001"
    row = ["2026-1-31", "ACTIVA", "EPS", *([""] * 10), ruc]
    with ZipFile(path, "w") as archive:
        archive.writestr("2026.txt", "\n".join("\t".join(r) for r in [header, row, row]))
    summary = eps_counts(path, {ruc})
    assert summary["ruc_vinculados"] == summary["duplicados"] == 1
    assert summary["datos"][0]["organizaciones"] == 1
    assert ruc not in str(summary)
