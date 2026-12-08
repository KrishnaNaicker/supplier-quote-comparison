"""Seed the database with realistic demo RFQs and supplier quotes.

Usage (from the backend/ folder):
    python seed.py          # seed only if the database has no RFQs
    python seed.py --reset  # drop all tables, recreate them and reseed
"""

import argparse
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.db import Base, SessionLocal, engine
from app.models import RFQ, Quote


def _quote(supplier: str, price: str, currency: str, lead: int, terms: str, remarks: str | None = None) -> Quote:
    return Quote(
        supplier_name=supplier,
        unit_price=Decimal(price),
        currency=currency,
        lead_time_days=lead,
        payment_terms=terms,
        remarks=remarks,
    )


def build_rfqs(today: date) -> list[RFQ]:
    brackets = RFQ(
        item_name="CNC-machined aluminium mounting bracket",
        specification="Al 6061-T6, clear anodised (Type II, 10-15 µm), ±0.05 mm on bore, per drawing BRK-1042 rev C",
        quantity=500,
        delivery_date=today + timedelta(days=45),
        notes="Mixed-currency quotes. Material test certificate (EN 10204 3.1) required with first shipment.",
    )
    # Mixed currencies: the cheapest is only obvious after conversion.
    brackets.quotes = [
        _quote("Precision Parts Pune Pvt Ltd", "412.50", "INR", 21, "Net 30", "Price includes anodising and packing"),
        _quote("Shenzhen Jinghong Machining Co.", "31.80", "CNY", 35, "30% advance, 70% before shipment", "FOB Shenzhen; freight extra"),
        _quote("Midwest CNC Works", "5.25", "USD", 28, "Net 45"),
        _quote("Bavaria Zerspanung GmbH", "4.60", "EUR", 30, "Net 60", "Includes FAI report"),
        _quote("Coimbatore Tooling Co.", "398.00", "INR", 25, "Net 30", "Anodising outsourced to approved vendor"),
    ]

    fasteners = RFQ(
        item_name="SS304 hex bolt M8×30 with nut and washer",
        specification="ISO 4017 hex bolt, A2-70 (SS304), plain finish; ISO 4032 nut and ISO 7089 washer",
        quantity=20000,
        delivery_date=today + timedelta(days=30),
        notes="Exact price tie: two suppliers quote the same total, the shorter lead time wins.",
    )
    fasteners.quotes = [
        _quote("Ludhiana Fasteners Ltd", "6.40", "INR", 14, "Net 30"),
        _quote("Rajkot Bolt & Nut Industries", "6.40", "INR", 10, "Net 45", "Packed in 500 pcs boxes"),
        _quote("Mumbai Industrial Supplies", "6.85", "INR", 7, "Advance payment", "Ex-stock"),
        _quote("Chennai Stainless Fasteners", "7.10", "INR", 5, "Net 30"),
        _quote("Ningbo Fastener Export Co.", "0.52", "CNY", 40, "LC at sight", "Sea freight, MOQ 50,000"),
    ]

    housings = RFQ(
        item_name="Injection-moulded ABS enclosure (top + bottom shell)",
        specification="ABS, black, UL94 HB, MT-11010 texture, wall 2.0 mm, mould tool T-221 (customer-owned)",
        quantity=2000,
        delivery_date=today + timedelta(days=60),
        notes="Tool already exists at the selected supplier's site; quote per set (top + bottom).",
    )
    housings.quotes = [
        _quote("Sri Balaji Polymers", "86.00", "INR", 18, "Net 30"),
        _quote("Pune Plastomoulds Pvt Ltd", "82.75", "INR", 24, "Net 45", "Tool transfer charges extra"),
        _quote("Ahmedabad Moulders", "91.20", "INR", 12, "50% advance, 50% on delivery"),
        _quote("Dongguan Precision Plastics", "1.02", "USD", 38, "T/T 30 days", "CIF Nhava Sheva"),
    ]

    return [brackets, fasteners, housings]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop all data and reseed")
    args = parser.parse_args()

    if args.reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with SessionLocal() as session:
        existing = session.scalar(select(func.count(RFQ.id)))
        if existing:
            print(f"Database already has {existing} RFQ(s); nothing to do. Use --reset to reseed.")
            return
        rfqs = build_rfqs(date.today())
        session.add_all(rfqs)
        session.commit()
        quotes = sum(len(r.quotes) for r in rfqs)
        print(f"Seeded {len(rfqs)} RFQs with {quotes} quotes.")


if __name__ == "__main__":
    main()
