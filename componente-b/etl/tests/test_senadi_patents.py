from etl.fuentes import senadi_patents
from etl.fuentes.senadi_patents import NO_SECTOR, aggregate, sector


class _Sheet:
    def __init__(self, rows):
        self.rows = rows

    def to_python(self):
        return self.rows


class _Book:
    sheets = {
        "2018": [
            ["FECHA DE PRESENTACIÓN", "PAÍS", "MODALIDAD", "SECTOR \nTECNOLOGICO"],
            ["2018-01-02", "ECUADOR                ", "DISEÑO INDUSTRIAL", ""],
            ["2018-12-28", "Estados Unidos", "PATENTES DE INVENCION PCT", "FARMACEÚTICO"],
            ["", "", "", ""],
        ],
        "2021": [
            ["Nro.", "FECHA DE PRESENTACIÓN", "PAÍS", "MODALIDAD", "SECTOR \nTECNOLOGICO"],
            ["SENADI-2021-1", "2021-01-05", "Ecuador", "PATENTE DE INVENCION", "BIOTEGNOLOGIA"],
            ["SENADI-2021-2", "2021-09-30", "Canadá", "MODELO DE UTILIDAD", "INGNIERIA"],
        ],
    }
    sheet_names = list(sheets)

    @classmethod
    def from_path(cls, _path):
        return cls()

    def get_sheet_by_name(self, name):
        return _Sheet(self.sheets[name])


def test_sector_variants_are_unified():
    assert sector("FARMACEÚTICO") == sector("farmaceutica ") == "Farmacéutica"
    assert sector("QUIMICA FARMACEUTICA") == "Farmacéutica"
    assert sector("BIOTEGNOLOGIA") == "Biotecnología"
    assert sector("N/A") == sector("") == NO_SECTOR


def test_aggregate_counts_residence_modality_and_partial_years(tmp_path, monkeypatch):
    import python_calamine

    monkeypatch.setattr(python_calamine, "CalamineWorkbook", _Book)
    path = tmp_path / "senadi.xlsx"
    path.write_bytes(b"x")
    result = aggregate(path)
    assert result["solicitudes"] == 4 and result["fechas_fuera_de_su_hoja"] == 0
    y2018, y2021 = result["anios"]["2018"], result["anios"]["2021"]
    assert (y2018["residentes"], y2018["no_residentes"]) == (1, 1)
    assert y2018["meses"] == ["01", "12"] and y2018["completo"] is False  # solo 2 meses con datos
    assert y2018["residentes_por_modalidad"] == {"Diseño industrial": 1}
    assert y2021["meses"] == ["01", "09"] and y2021["completo"] is False
    assert y2021["por_sector"] == {"Biotecnología": 1, "Ingeniería (sin detalle)": 1}
    assert senadi_patents.MODALITIES["PATENTES DE INVENCION PCT"] in y2018["por_modalidad"]
