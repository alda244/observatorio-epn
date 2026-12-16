from decimal import Decimal

import pytest

from etl.fuentes.bce_pib import annual_total


def test_annual_total_only_adds_raw_quarters_once():
    values = {f"2025.{q}": Decimal("250.5") for q in ("I", "II", "III", "IV")}
    assert annual_total({**values, "2026.I": 99}, values) == Decimal("1.002")


@pytest.mark.parametrize("value", [None, Decimal("251"), Decimal("0")])
def test_annual_total_requires_matching_quarters(value):
    demand = {f"2025.{q}": Decimal("250") for q in ("I", "II", "III", "IV")}
    with pytest.raises(ValueError, match="2025.III"):
        annual_total(demand, {**demand, "2025.III": value})
