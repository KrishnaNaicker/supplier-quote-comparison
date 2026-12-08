from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.db import Base, engine
from app.errors import register_error_handlers
from app.routers import quotes, rfqs


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Stozia RFQ – Supplier Quote Comparison", lifespan=lifespan)
register_error_handlers(app)
app.include_router(rfqs.router)
app.include_router(quotes.router)
