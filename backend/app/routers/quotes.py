from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.comparison import round_money, total_price
from app.db import get_db
from app.errors import APIError
from app.importer import MAX_FILE_BYTES, QuoteImportError, parse_quotes_file
from app.models import RFQ, Quote
from app.routers.rfqs import get_rfq_or_404
from app.schemas import ALLOWED_CURRENCIES, ImportResult, QuoteCreate, QuoteOut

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


@router.post("/rfqs/{rfq_id}/quotes/import", response_model=ImportResult)
def import_quotes(
    rfq_id: int,
    file: UploadFile = File(..., description="CSV (UTF-8) or XLSX, max 1 MB / 500 rows"),
    db: Session = Depends(get_db),
) -> ImportResult:
    """All-or-nothing import: if any row is invalid, nothing is saved."""
    rfq = get_rfq_or_404(db, rfq_id)
    content = file.file.read(MAX_FILE_BYTES + 1)  # +1 so oversize files are detected
    try:
        parsed = parse_quotes_file(file.filename, content)
    except QuoteImportError as exc:
        raise APIError(422, exc.message, exc.errors) from None

    db.add_all(Quote(rfq_id=rfq.id, **q.model_dump()) for q in parsed)
    db.commit()
    return ImportResult(imported=len(parsed))


@router.get("/currencies", response_model=list[str])
def list_currencies() -> list[str]:
    return list(ALLOWED_CURRENCIES)
