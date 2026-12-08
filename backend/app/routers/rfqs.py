from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import fx
from app.comparison import rank_quotes, round_money
from app.db import get_db
from app.errors import field_error, not_found
from app.models import RFQ, Quote
from app.schemas import (
    ALLOWED_CURRENCIES,
    ComparedQuote,
    ComparisonOut,
    FxInfo,
    PAST_DATE_MESSAGE,
    RFQCreate,
    RFQOut,
    RFQUpdate,
    normalize_currency,
)

router = APIRouter(prefix="/api/rfqs", tags=["rfqs"])

_quote_count = (
    select(func.count(Quote.id)).where(Quote.rfq_id == RFQ.id).correlate(RFQ).scalar_subquery()
)


def to_rfq_out(rfq: RFQ, quote_count: int) -> RFQOut:
    return RFQOut.model_validate({**rfq.__dict__, "quote_count": quote_count})


def get_rfq_or_404(db: Session, rfq_id: int) -> RFQ:
    rfq = db.get(RFQ, rfq_id)
    if rfq is None:
        raise not_found("RFQ", rfq_id)
    return rfq


@router.post("", response_model=RFQOut, status_code=status.HTTP_201_CREATED)
def create_rfq(payload: RFQCreate, db: Session = Depends(get_db)) -> RFQOut:
    rfq = RFQ(**payload.model_dump())
    db.add(rfq)
    db.commit()
    return to_rfq_out(rfq, 0)


@router.get("", response_model=list[RFQOut])
def list_rfqs(db: Session = Depends(get_db)) -> list[RFQOut]:
    rows = db.execute(select(RFQ, _quote_count).order_by(RFQ.delivery_date, RFQ.id)).all()
    return [to_rfq_out(rfq, count) for rfq, count in rows]


@router.get("/{rfq_id}", response_model=RFQOut)
def get_rfq(rfq_id: int, db: Session = Depends(get_db)) -> RFQOut:
    row = db.execute(select(RFQ, _quote_count).where(RFQ.id == rfq_id)).first()
    if row is None:
        raise not_found("RFQ", rfq_id)
    return to_rfq_out(*row)


@router.put("/{rfq_id}", response_model=RFQOut)
def update_rfq(rfq_id: int, payload: RFQUpdate, db: Session = Depends(get_db)) -> RFQOut:
    rfq = get_rfq_or_404(db, rfq_id)
    # An RFQ created weeks ago may now have a past date: keeping it is fine,
    # only *changing* it to a past date is rejected.
    if payload.delivery_date != rfq.delivery_date and payload.delivery_date < date.today():
        raise field_error("delivery_date", PAST_DATE_MESSAGE)

    for name, value in payload.model_dump().items():
        setattr(rfq, name, value)
    db.commit()
    quote_count = db.scalar(select(func.count(Quote.id)).where(Quote.rfq_id == rfq.id)) or 0
    return to_rfq_out(rfq, quote_count)


@router.delete("/{rfq_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_rfq(rfq_id: int, db: Session = Depends(get_db)) -> Response:
    """Deletes the RFQ; its quotes go with it via ON DELETE CASCADE."""
    db.delete(get_rfq_or_404(db, rfq_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{rfq_id}/comparison", response_model=ComparisonOut)
def compare_quotes(
    rfq_id: int,
    currency: str = Query(
        "USD", description=f"Currency to compare in: {', '.join(ALLOWED_CURRENCIES)}"
    ),
    db: Session = Depends(get_db),
) -> ComparisonOut:
    rfq = get_rfq_or_404(db, rfq_id)
    target = _validate_currency_param(currency)
    rates = fx.get_rates(target)

    ranked = rank_quotes(rfq.quantity, rfq.quotes, target, rates.rates)
    compared = [
        ComparedQuote.model_validate(
            {
                **r.quote.__dict__,
                "total_price": round_money(r.total_price),
                "converted_total": round_money(r.converted_total),
                "delta_vs_best_pct": round_money(r.delta_vs_best_pct),
                "rank": r.rank,
                "is_best": r.is_best,
            }
        )
        for r in ranked
    ]
    return ComparisonOut(
        rfq=to_rfq_out(rfq, len(rfq.quotes)),
        currency=target,
        fx=FxInfo(source=rates.source, date=rates.date),
        quotes=compared,
    )


def _validate_currency_param(value: str) -> str:
    try:
        return str(normalize_currency(value))
    except ValueError as exc:
        message = str(exc)
        raise field_error("currency", message[:1].upper() + message[1:]) from None
