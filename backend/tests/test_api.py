"""RFQ and quote endpoints: validation, 404s and the comparison endpoint."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app import fx
from tests.conftest import future, quote_payload, rfq_payload


def error_fields(response) -> dict[str, str]:
    return {e["field"]: e["message"] for e in response.json()["errors"]}


# ---------- create RFQ ----------


def test_create_rfq(client: TestClient):
    response = client.post("/api/rfqs", json=rfq_payload(item_name="  Bracket  ", notes="   "))

    assert response.status_code == 201
    body = response.json()
    assert body["item_name"] == "Bracket"  # trimmed
    assert body["notes"] is None  # blank -> null
    assert body["quote_count"] == 0


@pytest.mark.parametrize("quantity", [0, -5])
def test_create_rfq_rejects_non_positive_quantity(client: TestClient, quantity: int):
    response = client.post("/api/rfqs", json=rfq_payload(quantity=quantity))

    assert response.status_code == 422
    assert error_fields(response) == {"quantity": "Must be greater than 0"}


def test_create_rfq_rejects_past_delivery_date(client: TestClient):
    response = client.post("/api/rfqs", json=rfq_payload(delivery_date=future(-1)))

    assert response.status_code == 422
    assert error_fields(response) == {"delivery_date": "Cannot be in the past"}


def test_create_rfq_allows_today(client: TestClient):
    assert client.post("/api/rfqs", json=rfq_payload(delivery_date=future(0))).status_code == 201


def test_create_rfq_reports_all_missing_fields(client: TestClient):
    response = client.post("/api/rfqs", json={"notes": "only notes"})

    assert response.status_code == 422
    body = response.json()
    assert body["message"] == "Please fix 4 problems and try again"
    assert error_fields(response) == {
        "item_name": "This field is required",
        "specification": "This field is required",
        "quantity": "This field is required",
        "delivery_date": "This field is required",
    }


def test_create_rfq_rejects_blank_strings(client: TestClient):
    response = client.post("/api/rfqs", json=rfq_payload(item_name="   ", specification=""))
    assert error_fields(response) == {
        "item_name": "This field is required",
        "specification": "This field is required",
    }


# ---------- read RFQs ----------


def test_list_rfqs_sorted_by_delivery_date_with_quote_count(client: TestClient):
    late = client.post("/api/rfqs", json=rfq_payload(item_name="Late", delivery_date=future(90))).json()
    early = client.post("/api/rfqs", json=rfq_payload(item_name="Early", delivery_date=future(10))).json()
    client.post(f"/api/rfqs/{late['id']}/quotes", json=quote_payload())
    client.post(f"/api/rfqs/{late['id']}/quotes", json=quote_payload())

    body = client.get("/api/rfqs").json()

    assert [r["item_name"] for r in body] == ["Early", "Late"]
    assert [r["quote_count"] for r in body] == [0, 2]
    assert client.get(f"/api/rfqs/{early['id']}").json()["item_name"] == "Early"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/rfqs/999"),
        ("get", "/api/rfqs/999/comparison"),
        ("post", "/api/rfqs/999/quotes"),
    ],
)
def test_unknown_rfq_returns_404(client: TestClient, method: str, path: str):
    kwargs = {"json": quote_payload()} if method == "post" else {}
    response = getattr(client, method)(path, **kwargs)

    assert response.status_code == 404
    assert response.json() == {"message": "RFQ 999 not found", "errors": []}


def test_import_into_unknown_rfq_returns_404(client: TestClient):
    response = client.post(
        "/api/rfqs/999/quotes/import", files={"file": ("q.csv", b"supplier_name\n")}
    )
    assert response.status_code == 404


# ---------- quotes ----------


def test_create_quote_normalises_currency_and_computes_total(client: TestClient, rfq_id: int):
    response = client.post(
        f"/api/rfqs/{rfq_id}/quotes", json=quote_payload(unit_price="12.3456", currency=" eur ")
    )

    assert response.status_code == 201
    body = response.json()
    assert body["currency"] == "EUR"
    assert body["unit_price"] == "12.3456"  # exact, returned as a string
    assert body["total_price"] == "1234.56"  # 12.3456 x 100, rounded to 2 dp


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        ({"unit_price": "0"}, "unit_price", "Must be greater than 0"),
        ({"unit_price": "1.23456"}, "unit_price", "Must have at most 4 decimal places"),
        ({"unit_price": "abc"}, "unit_price", "Must be a number"),
        ({"currency": "AUD"}, "currency", "Must be one of INR, USD, EUR, GBP, CNY, JPY"),
        ({"lead_time_days": -1}, "lead_time_days", "Must be 0 or more"),
        ({"lead_time_days": 3651}, "lead_time_days", "Must be 3650 or less"),
        ({"payment_terms": ""}, "payment_terms", "This field is required"),
        ({"supplier_name": "x" * 201}, "supplier_name", "Must be at most 200 characters"),
    ],
)
def test_create_quote_validation(client: TestClient, rfq_id: int, overrides, field, message):
    response = client.post(f"/api/rfqs/{rfq_id}/quotes", json=quote_payload(**overrides))

    assert response.status_code == 422
    assert error_fields(response) == {field: message}


def test_currencies(client: TestClient):
    assert client.get("/api/currencies").json() == ["INR", "USD", "EUR", "GBP", "CNY", "JPY"]


# ---------- comparison endpoint ----------


@pytest.fixture
def fixed_rates(monkeypatch: pytest.MonkeyPatch):
    rates = fx.FxRates(
        base="USD",
        rates={"USD": Decimal(1), "EUR": Decimal("0.8"), "INR": Decimal(80),
               "GBP": Decimal("0.75"), "CNY": Decimal(7), "JPY": Decimal(150)},
        date="2026-12-01",
        source="live",
    )
    monkeypatch.setattr(fx, "get_rates", lambda base: rates)


def test_comparison_endpoint_ranks_and_converts(client: TestClient, rfq_id: int, fixed_rates):
    url = f"/api/rfqs/{rfq_id}/quotes"
    client.post(url, json=quote_payload(supplier_name="Euro", unit_price="4.20", currency="EUR"))
    client.post(url, json=quote_payload(supplier_name="Rupee", unit_price="400", currency="INR"))
    client.post(url, json=quote_payload(supplier_name="Dollar", unit_price="5.10", currency="USD"))

    response = client.get(f"/api/rfqs/{rfq_id}/comparison", params={"currency": "usd"})

    assert response.status_code == 200
    body = response.json()
    assert body["currency"] == "USD"
    assert body["fx"] == {"source": "live", "date": "2026-12-01"}
    assert body["rfq"]["id"] == rfq_id and body["rfq"]["quote_count"] == 3
    summary = [
        (q["supplier_name"], q["total_price"], q["converted_total"], q["delta_vs_best_pct"], q["rank"], q["is_best"])
        for q in body["quotes"]
    ]
    assert summary == [
        ("Rupee", "40000.00", "500.00", "0.00", 1, True),
        ("Dollar", "510.00", "510.00", "2.00", 2, False),
        ("Euro", "420.00", "525.00", "5.00", 3, False),
    ]


def test_comparison_falls_back_when_offline(client: TestClient, rfq_id: int):
    # conftest makes every live fetch fail.
    client.post(f"/api/rfqs/{rfq_id}/quotes", json=quote_payload())
    body = client.get(f"/api/rfqs/{rfq_id}/comparison", params={"currency": "INR"}).json()
    assert body["fx"]["source"] == "fallback"
    assert body["quotes"][0]["is_best"] is True


def test_comparison_with_no_quotes(client: TestClient, rfq_id: int):
    body = client.get(f"/api/rfqs/{rfq_id}/comparison").json()
    assert body["quotes"] == [] and body["currency"] == "USD"


def test_comparison_rejects_unknown_currency(client: TestClient, rfq_id: int):
    response = client.get(f"/api/rfqs/{rfq_id}/comparison", params={"currency": "BTC"})
    assert response.status_code == 422
    assert error_fields(response) == {"currency": "Must be one of INR, USD, EUR, GBP, CNY, JPY"}
