"""Money maths. Decimal everywhere: floats cannot represent cents exactly."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def installment_amount(principal: Decimal, monthly_rate: Decimal, installments: int) -> Decimal:
    """Fixed installment of a loan amortised with the Price (French) system."""
    if installments < 1:
        raise ValueError("installments must be at least 1")
    if monthly_rate < 0:
        raise ValueError("monthly_rate cannot be negative")
    if monthly_rate == 0:
        return (principal / installments).quantize(CENT, ROUND_HALF_UP)
    factor = (1 + monthly_rate) ** installments
    return (principal * monthly_rate * factor / (factor - 1)).quantize(CENT, ROUND_HALF_UP)
