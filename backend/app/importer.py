"""Parse and validate supplier-quote files (CSV or XLSX).

Both formats are turned into the same list of {column: text} row dicts, then
every row goes through the same QuoteCreate schema used by the JSON API.
Validation is all-or-nothing: the caller saves rows only if this returns
without raising.

Row numbers in errors match what a spreadsheet shows: the header is row 1.
"""

import csv
import io
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import PurePath
from typing import Any

from openpyxl import load_workbook
from pydantic import ValidationError

from app.schemas import QuoteCreate, friendly_error_message

MAX_FILE_BYTES = 1024 * 1024  # 1 MB
MAX_DATA_ROWS = 500
ALLOWED_EXTENSIONS = (".csv", ".xlsx")

REQUIRED_COLUMNS = ("supplier_name", "unit_price", "currency", "lead_time_days", "payment_terms")
OPTIONAL_COLUMNS = ("remarks",)
KNOWN_COLUMNS = REQUIRED_COLUMNS + OPTIONAL_COLUMNS


@dataclass
class QuoteImportError(Exception):
    message: str
    errors: list[dict[str, Any]] = field(default_factory=list)

    def __str__(self) -> str:
        return self.message


def parse_quotes_file(filename: str | None, content: bytes) -> list[QuoteCreate]:
    """Validate an uploaded file and return the parsed quotes.

    Raises QuoteImportError (file-level problem, or any row-level errors).
    """
    extension = PurePath(filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise QuoteImportError("Unsupported file type: please upload a .csv or .xlsx file")
    if len(content) > MAX_FILE_BYTES:
        raise QuoteImportError("File is too large: the maximum size is 1 MB")
    if not content:
        raise QuoteImportError("File is empty")

    raw_rows = _read_csv(content) if extension == ".csv" else _read_xlsx(content)
    return _validate(raw_rows)


# ---------- reading: both formats yield lists of trimmed strings ----------


def _read_csv(content: bytes) -> list[list[str]]:
    try:
        text = content.decode("utf-8-sig")  # strips a UTF-8 BOM if present (Excel adds one)
    except UnicodeDecodeError:
        raise QuoteImportError("CSV file must be UTF-8 encoded") from None
    try:
        return [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text, newline=""))]
    except csv.Error as exc:
        raise QuoteImportError(f"Could not read CSV file: {exc}") from None


def _read_xlsx(content: bytes) -> list[list[str]]:
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=False, data_only=True)
    except Exception:  # bad zip, not a workbook, corrupt XML, …
        raise QuoteImportError("Could not read Excel file: is it a valid .xlsx?") from None
    try:
        sheet = workbook.worksheets[0]
        # min_row=1 keeps row numbers aligned with Excel even if row 1 is blank.
        return [
            [_cell_to_text(value) for value in row]
            for row in sheet.iter_rows(min_row=1, max_row=sheet.max_row, values_only=True)
        ]
    finally:
        workbook.close()


def _cell_to_text(value: object) -> str:
    """Excel stores numbers as floats; turn them into text without float noise.

    repr(float) gives the shortest string that round-trips (12.5 -> "12.5"),
    which is what the user typed; integral floats become plain integers.
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(Decimal(repr(value)))
    return str(value).strip()


# ---------- validation ----------


def _validate(raw_rows: list[list[str]]) -> list[QuoteCreate]:
    if not raw_rows or not any(raw_rows[0]):
        raise QuoteImportError(
            "Missing header row: row 1 must contain the column names "
            f"({', '.join(KNOWN_COLUMNS)})"
        )

    columns = _parse_header(raw_rows[0])

    data_rows = [
        (row_number, cells)
        for row_number, cells in enumerate(raw_rows[1:], start=2)
        if any(cells)  # skip fully blank rows
    ]
    if not data_rows:
        raise QuoteImportError("File has no data rows: add at least one quote below the header")
    if len(data_rows) > MAX_DATA_ROWS:
        raise QuoteImportError(
            f"File has {len(data_rows)} data rows: the maximum is {MAX_DATA_ROWS}"
        )

    quotes: list[QuoteCreate] = []
    errors: list[dict[str, Any]] = []
    for row_number, cells in data_rows:
        if len(cells) > len(columns) and any(cells[len(columns):]):
            errors.append(
                {"row": row_number, "column": None, "message": "Row has more values than there are columns"}
            )
            continue
        # Blank cells are left out so missing values report as "required".
        row = {col: value for col, value in zip(columns, cells) if value != ""}
        try:
            quotes.append(QuoteCreate.model_validate(row))
        except ValidationError as exc:
            errors.extend(
                {
                    "row": row_number,
                    "column": str(err["loc"][0]) if err["loc"] else None,
                    "message": friendly_error_message(err),
                }
                for err in exc.errors()
            )

    if errors:
        bad_rows = len({e["row"] for e in errors})
        noun = "row has" if bad_rows == 1 else "rows have"
        raise QuoteImportError(
            f"{bad_rows} {noun} errors. Nothing was imported: fix the file and upload it again.",
            errors,
        )
    return quotes


def _parse_header(header: Iterable[str]) -> list[str]:
    columns = [cell.strip().lower() for cell in header]
    while columns and columns[-1] == "":  # ignore trailing empty header cells
        columns.pop()

    problems: list[str] = []
    if "" in columns:
        positions = [str(i) for i, c in enumerate(columns, start=1) if c == ""]
        problems.append(f"empty column name in column(s) {', '.join(positions)}")
    duplicates = sorted({c for c in columns if c and columns.count(c) > 1})
    if duplicates:
        problems.append(f"duplicate column(s): {', '.join(duplicates)}")
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        problems.append(f"missing required column(s): {', '.join(missing)}")
    unknown = [c for c in columns if c and c not in KNOWN_COLUMNS]
    if unknown:
        problems.append(f"unknown column(s): {', '.join(unknown)}")

    if problems:
        raise QuoteImportError(
            "Invalid header row: " + "; ".join(problems)
            + f". Expected columns: {', '.join(KNOWN_COLUMNS)} (remarks is optional)."
        )
    return columns
