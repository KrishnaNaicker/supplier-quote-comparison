"""FX rates: live fetch, caching and fallback (no real network)."""

from decimal import Decimal

import httpx
import pytest

from app import fx

# Capture the real implementation before conftest's autouse fixture patches it.
REAL_FETCH_LIVE = fx._fetch_live

LIVE_USD = {
    "amount": 1.0,
    "base": "USD",
    "date": "2026-12-07",
    "rates": {"CNY": 6.6657, "EUR": 0.92039, "GBP": 0.77009, "INR": 92.73, "JPY": 160.43},
}


def mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def real_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fx, "_fetch_live", REAL_FETCH_LIVE)


def test_live_rates_are_parsed_as_decimal(real_fetch):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=LIVE_USD)

    rates = fx.get_rates("usd", client=mock_client(handler))

    assert rates.source == "live"
    assert rates.date == "2026-12-07"
    assert rates.rates["EUR"] == Decimal("0.92039")  # via str(), so no float noise
    assert rates.rates["USD"] == Decimal(1)
    assert seen[0].url.params["base"] == "USD"


def test_live_rates_are_cached(real_fetch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=LIVE_USD)

    client = mock_client(handler)
    fx.get_rates("USD", client=client)
    fx.get_rates("USD", client=client)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "handler",
    [
        lambda req: (_ for _ in ()).throw(httpx.ConnectError("offline", request=req)),
        lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("slow", request=req)),
        lambda req: httpx.Response(503, text="unavailable"),
        lambda req: httpx.Response(200, text="not json"),
        lambda req: httpx.Response(200, json={"date": "2026-12-07", "rates": {"EUR": 0.9}}),  # missing currencies
    ],
    ids=["connect-error", "timeout", "http-503", "bad-json", "missing-currencies"],
)
def test_falls_back_when_live_fetch_fails(real_fetch, handler):
    rates = fx.get_rates("USD", client=mock_client(handler))

    assert rates.source == "fallback"
    assert rates.date == "2026-12-07"  # as_of from data/fx_fallback.json
    assert set(rates.rates) == {"INR", "USD", "EUR", "GBP", "CNY", "JPY"}
    assert rates.rates["USD"] == 1


def test_fallback_is_rebased_to_requested_currency():
    # conftest blocks the network, so this exercises the fallback file directly.
    rates = fx.get_rates("INR")
    assert rates.source == "fallback"
    assert rates.rates["INR"] == 1
    # File is EUR-based: 1 EUR = 100.751 INR, so 1 INR = 1/100.751 EUR.
    assert rates.rates["EUR"] == Decimal(1) / Decimal("100.751")


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_fallback_is_cached_briefly_then_live_is_retried(real_fetch, monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(fx.time, "monotonic", clock)
    calls = []
    online = False

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=LIVE_USD) if online else httpx.Response(500)

    client = mock_client(handler)
    assert fx.get_rates("USD", client=client).source == "fallback"
    assert len(calls) == 1

    # Within 5 minutes: fallback served from cache, no new network attempt.
    clock.now += fx.FALLBACK_CACHE_TTL_SECONDS - 1
    assert fx.get_rates("USD", client=client).source == "fallback"
    assert len(calls) == 1

    # After 5 minutes: live is tried again, and succeeds now.
    online = True
    clock.now += 2
    assert fx.get_rates("USD", client=client).source == "live"
    assert len(calls) == 2


def test_live_cache_expires_after_six_hours(real_fetch, monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(fx.time, "monotonic", clock)
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=LIVE_USD)

    client = mock_client(handler)
    fx.get_rates("USD", client=client)
    clock.now += fx.CACHE_TTL_SECONDS - 1
    fx.get_rates("USD", client=client)
    assert len(calls) == 1
    clock.now += 2
    fx.get_rates("USD", client=client)
    assert len(calls) == 2
