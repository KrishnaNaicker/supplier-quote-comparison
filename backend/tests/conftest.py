from collections.abc import Iterator
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app import fx
from app.db import Base, get_db, make_engine
from app.main import app


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Tests never hit the real FX API: a live fetch always 'fails' -> fallback."""

    def _blocked(*_args, **_kwargs):
        raise RuntimeError("network disabled in tests")

    monkeypatch.setattr(fx, "_fetch_live", _blocked)
    fx.clear_cache()
    yield
    fx.clear_cache()


@pytest.fixture
def session_factory() -> Iterator[sessionmaker[Session]]:
    engine = make_engine("sqlite://")  # fresh in-memory DB per test
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    def _get_db() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _get_db
    # Not used as a context manager, so the lifespan (create_all on the real DB) doesn't run.
    yield TestClient(app)
    app.dependency_overrides.clear()


def future(days: int = 30) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def rfq_payload(**overrides) -> dict:
    payload = {
        "item_name": "CNC aluminium bracket",
        "specification": "Al 6061-T6, anodised",
        "quantity": 100,
        "delivery_date": future(),
        "notes": "Test RFQ",
    }
    payload.update(overrides)
    return payload


def quote_payload(**overrides) -> dict:
    payload = {
        "supplier_name": "Acme Machining",
        "unit_price": "12.50",
        "currency": "USD",
        "lead_time_days": 14,
        "payment_terms": "Net 30",
        "remarks": None,
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def rfq_id(client: TestClient) -> int:
    response = client.post("/api/rfqs", json=rfq_payload())
    assert response.status_code == 201
    return response.json()["id"]
