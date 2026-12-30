from decimal import Decimal

import pytest

from api.repositories.gold import company_indicators


class Connection:
    def execute(self, statement, parameters):
        assert "public.v_gold_indicador" in str(statement)
        assert parameters == {"release": "a" * 64, "company": 7, "year": 2015}
        return self

    def mappings(self):
        return [
            {
                "value": Decimal("0.123456789012"),
                "value_exact": "0.1234567890123",
                "reason": None,
                "operand_ids": ["candidate"],
                "status": "calculated",
            }
        ]


def test_internal_gold_reader_preserves_decimal_and_lineage():
    rows = company_indicators(Connection(), "a" * 64, 7, 2015)
    assert rows[0]["value"] == Decimal("0.123456789012")
    assert rows[0]["value_exact"] == "0.1234567890123"
    assert rows[0]["operand_ids"] == ["candidate"]


@pytest.mark.parametrize(
    "fingerprint,company,year",
    [
        ("bad", 7, 2015),
        ("a" * 64, 0, 2015),
        ("a" * 64, 7, 0),
    ],
)
def test_internal_gold_reader_rejects_unpinned_or_invalid_keys(fingerprint, company, year):
    with pytest.raises(ValueError):
        company_indicators(Connection(), fingerprint, company, year)
