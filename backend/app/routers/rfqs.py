from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import not_found
from app.models import RFQ, Quote
from app.schemas import RFQCreate, RFQOut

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
