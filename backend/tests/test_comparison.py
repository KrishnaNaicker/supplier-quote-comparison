"""Pure comparison logic: totals, ranking, ties, currency conversion."""

from dataclasses import dataclass
from decimal import Decimal

import pytest

from app.comparison import rank_quotes, round_money, total_price


@dataclass
class Q:
    name: str
    unit_price: Decimal
    currency: str
    lead_time_days: int


def by_name(ranked):
    return {r.quote.name: r for r in ranked}


def test_total_price_is_unit_price_times_quantity_exactly():
    assert total_price(Decimal("12.3456"), 1000) == Decimal("12345.6000")
    # 0.1 x 3 is exactly 0.3 with Decimal (it would not be with float)
    assert total_price(Decimal("0.1"), 3) == Decimal("0.3")


def test_round_money_half_up():
    assert round_money(Decimal("1.005")) == Decimal("1.01")
    assert round_money(Decimal("2.004")) == Decimal("2.00")


def test_best_quote_is_lowest_total():
    quotes = [
        Q("A", Decimal("10.00"), "USD", 10),
        Q("B", Decimal("9.50"), "USD", 30),
        Q("C", Decimal("11.00"), "USD", 5),
    ]
    ranked = rank_quotes(100, quotes, "USD", {"USD": Decimal(1)})

    assert [r.quote.name for r in ranked] == ["B", "A", "C"]
    assert [r.rank for r in ranked] == [1, 2, 3]
    assert [r.is_best for r in ranked] == [True, False, False]
    assert ranked[0].total_price == Decimal("950.00")
    assert ranked[0].delta_vs_best_pct == 0
    assert round_money(by_name(ranked)["C"].delta_vs_best_pct) == Decimal("15.79")


def test_price_tie_is_broken_by_shorter_lead_time():
    quotes = [
        Q("Slow", Decimal("6.40"), "INR", 14),
        Q("Fast", Decimal("6.40"), "INR", 10),
    ]
    ranked = by_name(rank_quotes(20000, quotes, "INR", {"INR": Decimal(1)}))

    assert ranked["Fast"].is_best and ranked["Fast"].rank == 1
    assert not ranked["Slow"].is_best and ranked["Slow"].rank == 2
    assert ranked["Slow"].delta_vs_best_pct == 0  # same price, just slower


def test_full_tie_marks_all_tied_quotes_as_best():
    quotes = [
        Q("A", Decimal("5.00"), "USD", 7),
        Q("B", Decimal("5.00"), "USD", 7),
        Q("C", Decimal("5.01"), "USD", 7),
    ]
    ranked = by_name(rank_quotes(10, quotes, "USD", {"USD": Decimal(1)}))

    assert ranked["A"].is_best and ranked["B"].is_best
    assert ranked["A"].rank == ranked["B"].rank == 1
    assert not ranked["C"].is_best and ranked["C"].rank == 3  # competition ranking 1, 1, 3


def test_mixed_currency_conversion_with_fixed_rates():
    # Rates are "units of X per 1 USD".
    rates = {"USD": Decimal(1), "EUR": Decimal("0.80"), "INR": Decimal("80")}
    quotes = [
        Q("Euro", Decimal("4.20"), "EUR", 20),   # 420 EUR  -> 525.00 USD
        Q("Rupee", Decimal("400"), "INR", 10),  # 40000 INR -> 500.00 USD
        Q("Dollar", Decimal("5.10"), "USD", 5),  # 510 USD, no conversion
    ]
    ranked = by_name(rank_quotes(100, quotes, "USD", rates))

    assert ranked["Euro"].total_price == Decimal("420.00")
    assert ranked["Euro"].converted_total == Decimal("525")
    assert ranked["Rupee"].total_price == Decimal("40000")
    assert ranked["Rupee"].converted_total == Decimal("500")
    assert ranked["Dollar"].converted_total == ranked["Dollar"].total_price == Decimal("510.00")

    assert ranked["Rupee"].is_best and ranked["Rupee"].rank == 1
    assert ranked["Dollar"].rank == 2 and ranked["Euro"].rank == 3
    assert ranked["Euro"].delta_vs_best_pct == Decimal(5)


def test_comparison_uses_unrounded_values():
    # Both round to 3.33 but A is genuinely cheaper; it must win on its own.
    rates = {"USD": Decimal(1), "EUR": Decimal(3)}
    quotes = [
        Q("B", Decimal("3.334"), "USD", 1),
        Q("A", Decimal("10"), "EUR", 9),  # 10/3 = 3.3333...
    ]
    ranked = rank_quotes(1, quotes, "USD", rates)
    assert [r.quote.name for r in ranked] == ["A", "B"]
    assert [r.is_best for r in ranked] == [True, False]


def test_no_quotes_returns_empty_list():
    assert rank_quotes(10, [], "USD", {"USD": Decimal(1)}) == []


def test_missing_rate_raises():
    with pytest.raises(ValueError):
        rank_quotes(1, [Q("A", Decimal(1), "GBP", 1)], "USD", {"USD": Decimal(1)})
