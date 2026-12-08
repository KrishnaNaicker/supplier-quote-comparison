"""CSV/XLSX quote import: happy paths, row-level errors, all-or-nothing."""

import io
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.importer import MAX_DATA_ROWS, MAX_FILE_BYTES
from app.models import Quote

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
HEADER = "supplier_name,unit_price,currency,lead_time_days,payment_terms,remarks\n"


def upload(client: TestClient, rfq_id: int, filename: str, content: bytes):
    return client.post(f"/api/rfqs/{rfq_id}/quotes/import", files={"file": (filename, content)})


def quote_count(db: Session) -> int:
    return db.scalar(select(func.count(Quote.id)))


def test_csv_valid_import(client: TestClient, db: Session, rfq_id: int):
    content = (
        "﻿"  # Excel-style UTF-8 BOM
        "Supplier_Name , UNIT_PRICE,currency,lead_time_days,payment_terms,remarks\n"
        "Acme Machining,12.5,usd,14,Net 30,\n"
        ",,,,,\n"  # fully blank row is skipped
        '"Bharat Forge, Pune",1050.25,INR,21,"Net 45","Includes packing, freight"\n'
    ).encode("utf-8")

    response = upload(client, rfq_id, "quotes.csv", content)

    assert response.status_code == 200, response.json()
    assert response.json() == {"imported": 2}
    quotes = db.scalars(select(Quote).order_by(Quote.id)).all()
    assert [(q.supplier_name, q.unit_price, q.currency, q.remarks) for q in quotes] == [
        ("Acme Machining", Decimal("12.5"), "USD", None),
        ("Bharat Forge, Pune", Decimal("1050.25"), "INR", "Includes packing, freight"),
    ]


def test_sample_csv_imports(client: TestClient, rfq_id: int):
    content = (SAMPLES / "sample_quotes.csv").read_bytes()
    assert upload(client, rfq_id, "sample_quotes.csv", content).json() == {"imported": 5}


def test_csv_with_errors_returns_row_numbers_and_saves_nothing(
    client: TestClient, db: Session, rfq_id: int
):
    content = (
        HEADER
        + "Good Supplier,10,USD,5,Net 30,valid row\n"  # row 2
        + ",10,USD,5,Net 30,\n"  # row 3: missing supplier
        + "\n"  # row 4: blank, skipped (but still counted)
        + "Bad Price,-3,USD,5,Net 30,\n"  # row 5
        + "Bad Currency,10,AUD,soon,Net 30,\n"  # row 6: two errors
    ).encode()

    response = upload(client, rfq_id, "quotes.csv", content)

    assert response.status_code == 422
    body = response.json()
    assert "Nothing was imported" in body["message"]
    assert body["errors"] == [
        {"row": 3, "column": "supplier_name", "message": "This field is required"},
        {"row": 5, "column": "unit_price", "message": "Must be greater than 0"},
        {"row": 6, "column": "currency", "message": "Must be one of INR, USD, EUR, GBP, CNY, JPY"},
        {"row": 6, "column": "lead_time_days", "message": "Must be a whole number"},
    ]
    assert quote_count(db) == 0  # the valid row 2 was NOT saved either


def test_sample_csv_with_errors_is_rejected(client: TestClient, db: Session, rfq_id: int):
    content = (SAMPLES / "sample_quotes_with_errors.csv").read_bytes()
    response = upload(client, rfq_id, "sample_quotes_with_errors.csv", content)

    assert response.status_code == 422
    assert {e["row"] for e in response.json()["errors"]} == {3, 4, 5, 6}
    assert quote_count(db) == 0


def make_xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    for row in rows:
        wb.active.append(row)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def test_xlsx_import(client: TestClient, db: Session, rfq_id: int):
    content = make_xlsx(
        [
            ["supplier_name", "unit_price", "currency", "lead_time_days", "payment_terms", "remarks"],
            ["Acme Machining", 12.35, "usd", 14, "Net 30", None],  # numeric cells, as Excel stores them
            [None, None, None, None, None, None],  # blank row skipped
            ["Bavaria GmbH", 4.6, "EUR", 30.0, "Net 60", "FAI included"],
        ]
    )

    response = upload(client, rfq_id, "quotes.xlsx", content)

    assert response.status_code == 200, response.json()
    assert response.json() == {"imported": 2}
    prices = db.scalars(select(Quote.unit_price).order_by(Quote.id)).all()
    assert prices == [Decimal("12.35"), Decimal("4.6")]  # no float noise like 12.3499999


def test_xlsx_row_errors_use_spreadsheet_row_numbers(client: TestClient, db: Session, rfq_id: int):
    content = make_xlsx(
        [
            ["supplier_name", "unit_price", "currency", "lead_time_days", "payment_terms"],
            ["Good", 1, "USD", 1, "Net 30"],
            ["Bad", 1, "USD", 1.5, "Net 30"],  # row 3
        ]
    )
    response = upload(client, rfq_id, "quotes.xlsx", content)

    assert response.status_code == 422
    assert response.json()["errors"] == [
        {"row": 3, "column": "lead_time_days", "message": "Must be a whole number"}
    ]
    assert quote_count(db) == 0


def test_sample_xlsx_imports(client: TestClient, rfq_id: int):
    content = (SAMPLES / "sample_quotes.xlsx").read_bytes()
    assert upload(client, rfq_id, "sample_quotes.xlsx", content).json() == {"imported": 5}


@pytest.mark.parametrize(
    ("filename", "content", "message_part"),
    [
        ("quotes.pdf", b"%PDF", "Unsupported file type"),
        ("quotes.csv", b"", "File is empty"),
        ("quotes.csv", b"x" * (MAX_FILE_BYTES + 1), "too large"),
        ("quotes.csv", "supplier_name\ncafé".encode("latin-1"), "UTF-8"),
        ("quotes.csv", HEADER.encode(), "no data rows"),
        ("quotes.csv", b"supplier_name,unit_price,currency\nA,1,USD\n",
         "missing required column(s): lead_time_days, payment_terms"),
        ("quotes.csv", (HEADER.strip() + ",discount\nA,1,USD,1,Net 30,,5\n").encode(),
         "unknown column(s): discount"),
        ("quotes.csv", (HEADER + "A,1,USD,1,Net 30,\n" * (MAX_DATA_ROWS + 1)).encode(),
         "maximum is 500"),
        ("quotes.xlsx", b"definitely not a zip file", "Could not read Excel file"),
    ],
    ids=["extension", "empty", "too-large", "not-utf8", "no-rows", "missing-column",
         "unknown-column", "too-many-rows", "corrupt-xlsx"],
)
def test_file_level_errors(client: TestClient, db: Session, rfq_id: int, filename, content, message_part):
    response = upload(client, rfq_id, filename, content)

    assert response.status_code == 422
    assert message_part in response.json()["message"]
    assert quote_count(db) == 0


def test_exactly_500_rows_is_allowed(client: TestClient, rfq_id: int):
    content = (HEADER + "A,1,USD,1,Net 30,\n" * MAX_DATA_ROWS).encode()
    assert upload(client, rfq_id, "quotes.csv", content).json() == {"imported": 500}
