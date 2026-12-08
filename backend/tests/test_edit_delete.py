"""PUT/DELETE for RFQs and quotes: validation, 404s, and effects on the comparison."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import fx
from app.models import RFQ, Quote
from tests.conftest import future, quote_payload, rfq_payload


@pytest.fixture(autouse=True)
def usd_only_rates(monkeypatch: pytest.MonkeyPatch):
    """All quotes here are in USD, so the comparison needs no real conversion."""
    rates = fx.FxRates(
        base="USD",
        rates={c: Decimal(1) for c in ("INR", "USD", "EUR", "GBP", "CNY", "JPY")},
        date="2026-12-01",
        source="live",
    )
    monkeypatch.setattr(fx, "get_rates", lambda base: rates)


def add_quote(client: TestClient, rfq_id: int, **overrides) -> dict:
    response = client.post(f"/api/rfqs/{rfq_id}/quotes", json=quote_payload(**overrides))
    assert response.status_code == 201
    return response.json()


def comparison(client: TestClient, rfq_id: int) -> list[dict]:
    return client.get(f"/api/rfqs/{rfq_id}/comparison", params={"currency": "USD"}).json()["quotes"]


def best_suppliers(client: TestClient, rfq_id: int) -> list[str]:
    return [q["supplier_name"] for q in comparison(client, rfq_id) if q["is_best"]]


def error_fields(response) -> dict[str, str]:
    return {e["field"]: e["message"] for e in response.json()["errors"]}


# ---------- quotes ----------


def test_editing_quote_price_reranks_comparison(client: TestClient, rfq_id: int):
    add_quote(client, rfq_id, supplier_name="Alpha", unit_price="10.00")
    beta = add_quote(client, rfq_id, supplier_name="Beta", unit_price="12.00")
    assert best_suppliers(client, rfq_id) == ["Alpha"]

    response = client.put(
        f"/api/rfqs/{rfq_id}/quotes/{beta['id']}",
        json=quote_payload(supplier_name="Beta", unit_price="9.50", remarks="Revised"),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == beta["id"]
    assert body["unit_price"] == "9.50"
    assert body["total_price"] == "950.00"
    assert body["remarks"] == "Revised"
    assert best_suppliers(client, rfq_id) == ["Beta"]


def test_invalid_quote_edit_returns_422_and_changes_nothing(
    client: TestClient, db: Session, rfq_id: int
):
    quote = add_quote(client, rfq_id, unit_price="10.00", currency="USD")

    response = client.put(
        f"/api/rfqs/{rfq_id}/quotes/{quote['id']}",
        json=quote_payload(unit_price="-1", currency="AUD"),
    )

    assert response.status_code == 422
    assert error_fields(response) == {
        "unit_price": "Must be greater than 0",
        "currency": "Must be one of INR, USD, EUR, GBP, CNY, JPY",
    }
    stored = db.get(Quote, quote["id"])
    assert (stored.unit_price, stored.currency) == (Decimal("10.00"), "USD")


def test_deleting_best_quote_moves_best_to_next(client: TestClient, db: Session, rfq_id: int):
    best = add_quote(client, rfq_id, supplier_name="Cheapest", unit_price="8.00")
    add_quote(client, rfq_id, supplier_name="Middle", unit_price="9.00")
    add_quote(client, rfq_id, supplier_name="Dearest", unit_price="10.00")

    response = client.delete(f"/api/rfqs/{rfq_id}/quotes/{best['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert db.get(Quote, best["id"]) is None
    assert best_suppliers(client, rfq_id) == ["Middle"]
    assert [q["rank"] for q in comparison(client, rfq_id)] == [1, 2]


def test_quote_of_another_rfq_returns_404(client: TestClient, db: Session, rfq_id: int):
    other_rfq = client.post("/api/rfqs", json=rfq_payload(item_name="Other")).json()["id"]
    foreign = add_quote(client, other_rfq, unit_price="5.00")
    url = f"/api/rfqs/{rfq_id}/quotes/{foreign['id']}"

    put = client.put(url, json=quote_payload(unit_price="1.00"))
    delete = client.delete(url)

    for response in (put, delete):
        assert response.status_code == 404
        assert response.json() == {"message": f"Quote {foreign['id']} not found", "errors": []}
    assert db.get(Quote, foreign["id"]).unit_price == Decimal("5.00")  # untouched


@pytest.mark.parametrize(
    ("method", "path", "message"),
    [
        ("put", "/api/rfqs/999/quotes/1", "RFQ 999 not found"),
        ("delete", "/api/rfqs/999/quotes/1", "RFQ 999 not found"),
        ("put", "/api/rfqs/{rfq}/quotes/999", "Quote 999 not found"),
        ("delete", "/api/rfqs/{rfq}/quotes/999", "Quote 999 not found"),
        ("put", "/api/rfqs/999", "RFQ 999 not found"),
        ("delete", "/api/rfqs/999", "RFQ 999 not found"),
    ],
)
def test_unknown_ids_return_404(client: TestClient, rfq_id: int, method, path, message):
    url = path.format(rfq=rfq_id)
    body = quote_payload() if "/quotes/" in url else rfq_payload()
    kwargs = {"json": body} if method == "put" else {}

    response = getattr(client, method)(url, **kwargs)

    assert response.status_code == 404
    assert response.json() == {"message": message, "errors": []}


# ---------- RFQs ----------


def test_editing_rfq_quantity_changes_all_totals(client: TestClient, rfq_id: int):
    add_quote(client, rfq_id, supplier_name="A", unit_price="2.50")
    add_quote(client, rfq_id, supplier_name="B", unit_price="3.00")
    assert [q["total_price"] for q in comparison(client, rfq_id)] == ["250.00", "300.00"]

    response = client.put(f"/api/rfqs/{rfq_id}", json=rfq_payload(quantity=40, notes="Halved"))

    assert response.status_code == 200
    body = response.json()
    assert body["quantity"] == 40 and body["notes"] == "Halved"
    assert body["quote_count"] == 2
    assert [q["total_price"] for q in comparison(client, rfq_id)] == ["100.00", "120.00"]
    assert [q["converted_total"] for q in comparison(client, rfq_id)] == ["100.00", "120.00"]


@pytest.fixture
def past_rfq(db: Session) -> RFQ:
    """An RFQ created a while ago whose required-by date has since passed."""
    rfq = RFQ(
        item_name="Old RFQ",
        specification="Spec",
        quantity=10,
        delivery_date=date.today() - timedelta(days=5),
    )
    db.add(rfq)
    db.commit()
    return rfq


def test_editing_rfq_with_unchanged_past_date_is_allowed(client: TestClient, past_rfq: RFQ):
    payload = rfq_payload(
        item_name="Old RFQ (renamed)", delivery_date=past_rfq.delivery_date.isoformat()
    )

    response = client.put(f"/api/rfqs/{past_rfq.id}", json=payload)

    assert response.status_code == 200
    assert response.json()["item_name"] == "Old RFQ (renamed)"
    assert response.json()["delivery_date"] == past_rfq.delivery_date.isoformat()


def test_changing_rfq_date_to_another_past_date_is_rejected(
    client: TestClient, db: Session, past_rfq: RFQ
):
    payload = rfq_payload(item_name="Renamed", delivery_date=future(-10))

    response = client.put(f"/api/rfqs/{past_rfq.id}", json=payload)

    assert response.status_code == 422
    assert error_fields(response) == {"delivery_date": "Cannot be in the past"}
    db.refresh(past_rfq)
    assert past_rfq.item_name == "Old RFQ"  # nothing changed


def test_changing_rfq_date_to_a_future_date_is_allowed(client: TestClient, past_rfq: RFQ):
    response = client.put(f"/api/rfqs/{past_rfq.id}", json=rfq_payload(delivery_date=future(7)))
    assert response.status_code == 200
    assert response.json()["delivery_date"] == future(7)


def test_invalid_rfq_edit_returns_422_and_changes_nothing(
    client: TestClient, db: Session, rfq_id: int
):
    response = client.put(
        f"/api/rfqs/{rfq_id}", json=rfq_payload(item_name="  ", quantity=0)
    )

    assert response.status_code == 422
    assert error_fields(response) == {
        "item_name": "This field is required",
        "quantity": "Must be greater than 0",
    }
    stored = db.get(RFQ, rfq_id)
    assert (stored.item_name, stored.quantity) == ("CNC aluminium bracket", 100)


def test_deleting_rfq_removes_its_quotes(client: TestClient, db: Session, rfq_id: int):
    other_rfq = client.post("/api/rfqs", json=rfq_payload(item_name="Keep me")).json()["id"]
    add_quote(client, rfq_id)
    add_quote(client, rfq_id)
    kept = add_quote(client, other_rfq)

    response = client.delete(f"/api/rfqs/{rfq_id}")

    assert response.status_code == 204
    assert client.get(f"/api/rfqs/{rfq_id}").status_code == 404
    assert db.scalar(select(func.count(Quote.id)).where(Quote.rfq_id == rfq_id)) == 0
    assert db.get(Quote, kept["id"]) is not None  # other RFQs are untouched
    assert [r["item_name"] for r in client.get("/api/rfqs").json()] == ["Keep me"]
