from decimal import Decimal

import pytest

from credit_offers.finance import installment_amount


def test_price_table_matches_known_value() -> None:
    # 1000 at 1% a month over 12 months is a textbook example: 88.85.
    assert installment_amount(Decimal(1000), Decimal("0.01"), 12) == Decimal("88.85")


def test_zero_rate_splits_principal_evenly() -> None:
    assert installment_amount(Decimal(1200), Decimal(0), 12) == Decimal("100.00")


@pytest.mark.parametrize(("rate", "installments"), [("-0.01", 12), ("0.01", 0)])
def test_rejects_invalid_input(rate: str, installments: int) -> None:
    with pytest.raises(ValueError):
        installment_amount(Decimal(1000), Decimal(rate), installments)
