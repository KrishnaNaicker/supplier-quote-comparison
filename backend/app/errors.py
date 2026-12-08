"""Consistent JSON error responses.

Every error body has the shape {"message": str, "errors": [...]}:
- 404 etc.:          {"message": "RFQ 7 not found", "errors": []}
- 422 request body:  {"message": "...", "errors": [{"field": "quantity", "message": "..."}]}
- 422 file import:   {"message": "...", "errors": [{"row": 3, "column": "currency", "message": "..."}]}
"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas import friendly_error_message


class APIError(Exception):
    def __init__(self, status_code: int, message: str, errors: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.errors = errors or []


def not_found(what: str, id_: int) -> APIError:
    return APIError(404, f"{what} {id_} not found")


def field_error(field: str, message: str) -> APIError:
    """A 422 for one field, in the same shape as request validation errors."""
    return APIError(422, "Please fix 1 problem and try again", [{"field": field, "message": message}])


def _body(message: str, errors: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"message": message, "errors": errors or []}


def _field_name(loc: tuple[int | str, ...]) -> str:
    # Drop the "body"/"query"/"path" prefix FastAPI adds; keep the field path.
    parts = [str(p) for p in loc[1:]] if len(loc) > 1 else [str(p) for p in loc]
    return ".".join(parts)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def _api_error(_req: Request, exc: APIError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=_body(exc.message, exc.errors))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_req: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code, content=_body(str(exc.detail)), headers=exc.headers
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_req: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"field": _field_name(tuple(e["loc"])), "message": friendly_error_message(e)}
            for e in exc.errors()
        ]
        noun = "problem" if len(errors) == 1 else "problems"
        return JSONResponse(
            status_code=422,
            content=_body(f"Please fix {len(errors)} {noun} and try again", errors),
        )
