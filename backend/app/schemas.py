"""Pydantic request/response schemas and validation rules.

QuoteCreate is the single source of truth for quote validation: both the JSON
endpoint and the CSV/XLSX importer validate rows through it.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import ErrorDetails

ALLOWED_CURRENCIES: tuple[str, ...] = ("INR", "USD", "EUR", "GBP", "CNY", "JPY")

# Large enough for any real order, small enough to stay inside SQLite's 64-bit INTEGER.
MAX_QUANTITY = 1_000_000_000

RequiredStr200 = Annotated[str, Field(min_length=1, max_length=200)]


def _blank_to_none(value: object) -> object:
    if isinstance(value, str) and not value.strip():
        return None
    return value


def normalize_currency(value: object) -> object:
    """Uppercase/trim, then check against ALLOWED_CURRENCIES."""
    if not isinstance(value, str):
        return value  # let the str type check produce the error
    code = value.strip().upper()
    if code not in ALLOWED_CURRENCIES:
        raise ValueError(f"must be one of {', '.join(ALLOWED_CURRENCIES)}")
    return code


def _as_utc(value: datetime) -> datetime:
    # SQLite drops tzinfo; every timestamp we store is UTC.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


# ---------- RFQ ----------


PAST_DATE_MESSAGE = "Cannot be in the past"


class RFQUpdate(BaseModel):
    """Full RFQ body for PUT.

    The past-date rule depends on the stored value (an unchanged date may
    already be in the past), so the router checks it, not this schema.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    item_name: RequiredStr200
    specification: str = Field(min_length=1, description="Material / specification")
    quantity: int = Field(gt=0, le=MAX_QUANTITY)
    delivery_date: date = Field(description="Date the goods are required by")
    notes: str | None = None

    _notes_blank = field_validator("notes", mode="before")(_blank_to_none)


class RFQCreate(RFQUpdate):
    @field_validator("delivery_date")
    @classmethod
    def delivery_date_not_in_past(cls, value: date) -> date:
        if value < date.today():
            raise ValueError(PAST_DATE_MESSAGE)
        return value


class RFQOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_name: str
    specification: str
    quantity: int
    delivery_date: date
    notes: str | None
    created_at: datetime
    quote_count: int

    _utc = field_validator("created_at")(_as_utc)


# ---------- Quote ----------


class QuoteCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    supplier_name: RequiredStr200
    unit_price: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    currency: str = Field(description=f"ISO code, one of {', '.join(ALLOWED_CURRENCIES)}")
    lead_time_days: int = Field(ge=0, le=3650)
    payment_terms: RequiredStr200
    remarks: str | None = None

    _currency = field_validator("currency", mode="before")(normalize_currency)
    _remarks_blank = field_validator("remarks", mode="before")(_blank_to_none)


class QuoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rfq_id: int
    supplier_name: str
    unit_price: Decimal
    currency: str
    lead_time_days: int
    payment_terms: str
    remarks: str | None
    created_at: datetime
    total_price: Decimal = Field(description="unit_price x RFQ quantity, in the quote's currency")

    _utc = field_validator("created_at")(_as_utc)


# ---------- Comparison ----------


class ComparedQuote(QuoteOut):
    converted_total: Decimal = Field(description="total_price converted to the comparison currency")
    delta_vs_best_pct: Decimal = Field(description="% above the best converted total")
    rank: int
    is_best: bool


class FxInfo(BaseModel):
    source: Literal["live", "fallback"]
    date: str


class ComparisonOut(BaseModel):
    rfq: RFQOut
    currency: str
    fx: FxInfo
    quotes: list[ComparedQuote]


# ---------- Import / errors ----------


class ImportResult(BaseModel):
    imported: int


def friendly_error_message(error: ErrorDetails) -> str:
    """Turn a Pydantic error into a short human-readable sentence."""
    kind = error["type"]
    ctx = error.get("ctx") or {}
    if kind == "missing" or (kind == "string_too_short" and ctx.get("min_length") == 1):
        return "This field is required"
    if kind == "value_error":
        # Our own validators: "Value error, cannot be in the past" -> "Cannot be in the past"
        message = str(ctx.get("error", error["msg"]))
        return message[:1].upper() + message[1:]
    simple = {
        "greater_than": "Must be greater than {gt}",
        "greater_than_equal": "Must be {ge} or more",
        "less_than_equal": "Must be {le} or less",
        "string_too_long": "Must be at most {max_length} characters",
        "decimal_max_places": "Must have at most {decimal_places} decimal places",
        "decimal_max_digits": "Must have at most {max_digits} digits",
        "decimal_parsing": "Must be a number",
        "decimal_type": "Must be a number",
        "finite_number": "Must be a number",
        "int_parsing": "Must be a whole number",
        "int_type": "Must be a whole number",
        "int_from_float": "Must be a whole number",
        "date_from_datetime_parsing": "Must be a date in YYYY-MM-DD format",
        "date_parsing": "Must be a date in YYYY-MM-DD format",
        "date_type": "Must be a date in YYYY-MM-DD format",
        "string_type": "Must be text",
    }
    if kind in simple:
        return simple[kind].format(**ctx)
    return error["msg"]
