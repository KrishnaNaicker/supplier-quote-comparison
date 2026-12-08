"""Foreign-exchange rates: live ECB rates from Frankfurter, with an offline fallback.

Rates are expressed as "units of currency X per 1 unit of base", the same
convention Frankfurter uses, so converting an amount in X to the base is
`amount / rates[X]`.
"""

import json
import logging
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Literal

import httpx

from app.schemas import ALLOWED_CURRENCIES

logger = logging.getLogger(__name__)

FRANKFURTER_URL = "https://api.frankfurter.dev/v1/latest"
TIMEOUT_SECONDS = 3.0
CACHE_TTL_SECONDS = 6 * 60 * 60
# After a failed live fetch, serve the fallback for a short while instead of
# making every request wait for the timeout again while offline.
FALLBACK_CACHE_TTL_SECONDS = 5 * 60
FALLBACK_PATH = Path(__file__).resolve().parent.parent / "data" / "fx_fallback.json"


@dataclass(frozen=True)
class FxRates:
    base: str
    rates: dict[str, Decimal]  # every allowed currency, including base (= 1)
    date: str
    source: Literal["live", "fallback"]


# base currency -> (monotonic expiry time, rates)
_cache: dict[str, tuple[float, FxRates]] = {}


def clear_cache() -> None:
    _cache.clear()


def get_rates(base: str, client: httpx.Client | None = None) -> FxRates:
    """Rates for converting any allowed currency into `base`.

    Tries the live API (cached for 6 hours); on any failure falls back to the
    bundled data/fx_fallback.json (cached for 5 minutes, then live is retried).
    Never raises for network problems.
    """
    base = base.upper()
    if base not in ALLOWED_CURRENCIES:
        raise ValueError(f"Unsupported currency {base!r}")

    cached = _cache.get(base)
    if cached and time.monotonic() < cached[0]:
        return cached[1]

    try:
        rates = _fetch_live(base, client)
        ttl = CACHE_TTL_SECONDS
    except Exception as exc:  # network error, bad status, malformed JSON, missing currency…
        logger.warning("Live FX fetch failed for %s, using fallback rates: %s", base, exc)
        rates = _load_fallback(base)
        ttl = FALLBACK_CACHE_TTL_SECONDS

    _cache[base] = (time.monotonic() + ttl, rates)
    return rates


def _fetch_live(base: str, client: httpx.Client | None = None) -> FxRates:
    symbols = ",".join(c for c in ALLOWED_CURRENCIES if c != base)
    params = {"base": base, "symbols": symbols}
    if client is None:
        with httpx.Client(timeout=TIMEOUT_SECONDS) as own_client:
            response = own_client.get(FRANKFURTER_URL, params=params)
    else:
        response = client.get(FRANKFURTER_URL, params=params, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    data = response.json()

    rates = {code: Decimal(str(rate)) for code, rate in data["rates"].items()}
    rates[base] = Decimal(1)
    return FxRates(base=base, rates=_require_all(rates), date=str(data["date"]), source="live")


def _load_fallback(base: str) -> FxRates:
    data = json.loads(FALLBACK_PATH.read_text(encoding="utf-8"))
    per_file_base = {code: Decimal(str(rate)) for code, rate in data["rates"].items()}
    # Re-base: units of X per 1 `base` = (X per 1 file_base) / (base per 1 file_base)
    base_rate = per_file_base[base]
    rates = {code: rate / base_rate for code, rate in per_file_base.items()}
    rates[base] = Decimal(1)
    return FxRates(base=base, rates=_require_all(rates), date=data["as_of"], source="fallback")


def _require_all(rates: dict[str, Decimal]) -> dict[str, Decimal]:
    missing = [c for c in ALLOWED_CURRENCIES if c not in rates]
    if missing:
        raise ValueError(f"FX rates missing for: {', '.join(missing)}")
    bad = [c for c in ALLOWED_CURRENCIES if not rates[c].is_finite() or rates[c] <= 0]
    if bad:
        raise ValueError(f"FX rates invalid for: {', '.join(bad)}")
    return {c: rates[c] for c in ALLOWED_CURRENCIES}
