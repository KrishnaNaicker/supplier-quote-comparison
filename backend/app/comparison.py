"""Quote pricing and comparison logic. Pure functions: no DB, no network.

Ranking rule: cheapest converted total first; ties on price are broken by the
shorter lead time. Quotes that tie on BOTH keys share the same rank, and every
quote sharing rank 1 is marked as best.

All comparisons use unrounded Decimals; round only at the API boundary.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Generic, Protocol, TypeVar

CENT = Decimal("0.01")
HUNDRED = Decimal(100)


class QuoteLike(Protocol):
    @property
    def unit_price(self) -> Decimal: ...
    @property
    def currency(self) -> str: ...
    @property
    def lead_time_days(self) -> int: ...


Q = TypeVar("Q", bound=QuoteLike)


@dataclass(frozen=True)
class RankedQuote(Generic[Q]):
    quote: Q
    total_price: Decimal  # in the quote's own currency
    converted_total: Decimal  # in the target currency
    delta_vs_best_pct: Decimal
    rank: int
    is_best: bool


def total_price(unit_price: Decimal, quantity: int) -> Decimal:
    """Total = unit price x RFQ quantity, exact (never rounded here)."""
    return unit_price * quantity


def convert(amount: Decimal, from_currency: str, to_currency: str, rates: Mapping[str, Decimal]) -> Decimal:
    """Convert using rates quoted as 'units of X per 1 unit of to_currency'."""
    if from_currency == to_currency:
        return amount
    try:
        rate = rates[from_currency]
    except KeyError:
        raise ValueError(f"No FX rate for {from_currency} -> {to_currency}") from None
    return amount / rate


def rank_quotes(
    quantity: int,
    quotes: Sequence[Q],
    target_currency: str,
    rates: Mapping[str, Decimal],
) -> list[RankedQuote[Q]]:
    """Return quotes sorted best-first with totals, conversion, rank and delta."""
    priced = []
    for quote in quotes:
        total = total_price(quote.unit_price, quantity)
        converted = convert(total, quote.currency, target_currency, rates)
        priced.append((quote, total, converted))

    # sorted() is stable, so equal quotes keep their input (creation) order.
    priced.sort(key=lambda p: (p[2], p[0].lead_time_days))
    if not priced:
        return []

    best_key = (priced[0][2], priced[0][0].lead_time_days)
    best_total = best_key[0]

    ranked: list[RankedQuote[Q]] = []
    previous_key: tuple[Decimal, int] | None = None
    rank = 0
    for position, (quote, total, converted) in enumerate(priced, start=1):
        key = (converted, quote.lead_time_days)
        if key != previous_key:  # standard competition ranking: 1, 1, 3
            rank = position
            previous_key = key
        ranked.append(
            RankedQuote(
                quote=quote,
                total_price=total,
                converted_total=converted,
                delta_vs_best_pct=(converted - best_total) / best_total * HUNDRED,
                rank=rank,
                is_best=key == best_key,
            )
        )
    return ranked


def round_money(value: Decimal) -> Decimal:
    """Round to 2 dp for display. Only call this at the API boundary."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)
