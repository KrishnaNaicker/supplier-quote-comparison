from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.comparison import round_money, total_price
from app.db import get_db
from app.models import RFQ, Quote
from app.routers.rfqs import get_rfq_or_404
from app.schemas import ALLOWED_CURRENCIES, QuoteCreate, QuoteOut

router = APIRouter(prefix="/api", tags=["quotes"])


def to_quote_out(quote: Quote, rfq: RFQ) -> QuoteOut:
    total = round_money(total_price(quote.unit_price, rfq.quantity))
    return QuoteOut.model_validate({**quote.__dict__, "total_price": total})


@router.post(
    "/rfqs/{rfq_id}/quotes", response_model=QuoteOut, status_code=status.HTTP_201_CREATED
)
def create_quote(rfq_id: int, payload: QuoteCreate, db: Session = Depends(get_db)) -> QuoteOut:
    rfq = get_rfq_or_404(db, rfq_id)
    quote = Quote(rfq_id=rfq.id, **payload.model_dump())
    db.add(quote)
    db.commit()
    return to_quote_out(quote, rfq)


@router.get("/currencies", response_model=list[str])
def list_currencies() -> list[str]:
    return list(ALLOWED_CURRENCIES)
