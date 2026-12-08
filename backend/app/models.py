"""ORM models: one RFQ has many supplier quotes.

total_price is deliberately not stored: it is always unit_price x rfq.quantity,
computed on read, so it can never go stale if the RFQ quantity changes.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.db import Base


class DecimalText(TypeDecorator[Decimal]):
    """Stores Decimal as TEXT so money round-trips exactly.

    SQLite has no real DECIMAL type (NUMERIC columns are stored as float),
    so the plain-text representation is the only lossless option.
    """

    impl = String
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        if not isinstance(value, Decimal):
            raise TypeError(f"DecimalText expects Decimal, got {type(value).__name__}")
        return format(value, "f")

    def process_result_value(self, value: str | None, dialect: Dialect) -> Decimal | None:
        return None if value is None else Decimal(value)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RFQ(Base):
    __tablename__ = "rfqs"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_rfqs_quantity_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    item_name: Mapped[str] = mapped_column(String(200))
    specification: Mapped[str] = mapped_column(Text)
    quantity: Mapped[int]
    delivery_date: Mapped[date]
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    quotes: Mapped[list["Quote"]] = relationship(
        back_populates="rfq",
        cascade="all, delete-orphan",
        passive_deletes=True,  # let the DB's ON DELETE CASCADE do the work
        order_by="Quote.id",
    )


class Quote(Base):
    __tablename__ = "quotes"
    __table_args__ = (
        CheckConstraint("lead_time_days BETWEEN 0 AND 3650", name="ck_quotes_lead_time_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    rfq_id: Mapped[int] = mapped_column(ForeignKey("rfqs.id", ondelete="CASCADE"), index=True)
    supplier_name: Mapped[str] = mapped_column(String(200))
    unit_price: Mapped[Decimal] = mapped_column(DecimalText)
    currency: Mapped[str] = mapped_column(String(3))
    lead_time_days: Mapped[int]
    payment_terms: Mapped[str] = mapped_column(String(200))
    remarks: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    rfq: Mapped[RFQ] = relationship(back_populates="quotes")
