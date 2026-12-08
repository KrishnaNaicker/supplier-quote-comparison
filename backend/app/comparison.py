"""Quote pricing and comparison logic. Pure functions: no DB, no network."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def total_price(unit_price: Decimal, quantity: int) -> Decimal:
    """Total = unit price x RFQ quantity, exact (never rounded here)."""
    return unit_price * quantity


def round_money(value: Decimal) -> Decimal:
    """Round to 2 dp for display. Only call this at the API boundary."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)
