from decimal import Decimal

import pytest

from etl.fuentes.enesem import VARIABLES, weighted_totals


def test_poststratified_totals_preserve_signed_values():
    values = {field: "3,1" for field in VARIABLES.values() if field}
    row = dict(values, id_empresa="001", cod_letra="C", f_exp="2,5")
    other = {**row, "id_empresa": "002", "cod_letra": "G", "fbkf_1": "-1"}
    size, totals = weighted_totals([row, other])
    assert size == 2
    assert totals["C"]["empresas"] == Decimal("2.5")
    assert totals["TOTAL"]["formacion_bruta_capital_fijo_usd"] == Decimal("5.25")
    with pytest.raises(ValueError):
        weighted_totals([row, row])
    with pytest.raises(ValueError):
        weighted_totals([{**row, "f_exp": "0"}])
