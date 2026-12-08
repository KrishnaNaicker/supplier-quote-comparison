"""Generate samples/sample_quotes.xlsx from samples/sample_quotes.csv.

Run from the repo root with the backend venv (it needs openpyxl):
    backend/venv/bin/python samples/make_sample_xlsx.py
"""

import csv
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).resolve().parent


def main() -> None:
    with open(HERE / "sample_quotes.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))

    wb = Workbook()
    ws = wb.active
    ws.title = "Quotes"
    ws.append(rows[0])
    for supplier, price, currency, lead, terms, remarks in rows[1:]:
        # Numeric cells, as a user would type them in Excel.
        ws.append([supplier, Decimal(price), currency, int(lead), terms, remarks or None])
    for column, width in zip("ABCDEF", (34, 12, 10, 16, 34, 28)):
        ws.column_dimensions[column].width = width

    out = HERE / "sample_quotes.xlsx"
    wb.save(out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
