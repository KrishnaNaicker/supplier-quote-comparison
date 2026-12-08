# Quotewise

Quotewise is a small full-stack tool for comparing supplier quotes. A procurement user creates an RFQ (request for quotation) for an item, adds supplier quotes by hand or imports them from a CSV or Excel file, and gets a ranked comparison table. Every total is converted to one currency, and the best quote (lowest total, with shorter lead time as the tie-breaker) is highlighted. The backend is FastAPI + SQLite and the frontend is React + TypeScript.

| RFQ list | Quote comparison (INR, with a price tie) |
| --- | --- |
| ![RFQ list](docs/screenshots/rfq-list.png) | ![Quote comparison](docs/screenshots/comparison.png) |

Importing `samples/sample_quotes_with_errors.csv` (nothing is saved and every error is listed by spreadsheet row):

![Import errors](docs/screenshots/import-errors.png)

## Features

- Create RFQs: item, material/specification, quantity, required-by date, notes.
- Add supplier quotes one at a time: supplier, unit price, currency, lead time, payment terms, remarks.
- Import quotes from CSV or Excel (.xlsx), all-or-nothing, with errors listed by row and column.
- Comparison table: total = unit price × quantity, ranked, with the best quote highlighted, % above best, and sortable columns.
- Compare in any of 6 currencies (INR, USD, EUR, GBP, CNY, JPY) using live ECB rates, with an offline fallback.
- Edit and delete RFQs and quotes, with an inline confirmation before deleting.
- Validation on both sides: field errors appear under the matching input. The backend is the source of truth.

## Tech stack

| Layer | Tech | Why |
| --- | --- | --- |
| API | Python 3.11+, FastAPI | Typed request/response models, validation via Pydantic, free OpenAPI docs at `/docs` |
| Validation | Pydantic v2 | One `QuoteCreate` schema validates both the JSON endpoint and every imported file row |
| Database | SQLite + SQLAlchemy 2.1 (typed ORM) | Zero setup. The ORM keeps the code database-agnostic |
| FX rates | httpx + Frankfurter API | Free ECB reference rates, no API key. httpx's mock transport makes FX testable offline |
| Excel | openpyxl | Reads `.xlsx` without needing Excel or LibreOffice |
| Tests | pytest | In-memory SQLite, FX mocked, no network |
| Frontend | React 19, TypeScript (strict), Vite, react-router-dom | Small, typed, fast dev server with an `/api` proxy (no CORS setup) |
| Styling | Plain CSS + CSS variables, IBM Plex via `@fontsource` | No UI library needed at this size. Fonts are self-hosted, no CDN |

## Running locally

**Prerequisites:** Python 3.11+ and Node 22 (Vite needs Node 20.19+ or 22.12+).

### Backend (port 8000)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python seed.py                    # 3 sample RFQs with 14 quotes; `python seed.py --reset` wipes and reseeds
uvicorn app.main:app --reload
```

The API is at http://localhost:8000/api, with interactive docs at http://localhost:8000/docs. Tables are created automatically on startup in `backend/rfq.db`.

### Frontend (port 5173)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite dev server forwards `/api` to `localhost:8000`, so start the backend first.

### Tests and build

```bash
cd backend && pytest              # 78 tests, in-memory SQLite, no network
cd frontend && npm run build      # type-check (tsc) + production bundle in frontend/dist
```

**Internet access:** currency conversion fetches live ECB rates. Offline, the backend falls back to the bundled rates in `backend/data/fx_fallback.json`, and the UI says so with an amber "Offline — using bundled rates" note. Everything else works without a network.

## Data model

Two tables, one-to-many: an RFQ has many quotes, and deleting an RFQ deletes its quotes (`ON DELETE CASCADE`).

**`rfqs`**

| Column | Type | Rules |
| --- | --- | --- |
| `id` | integer PK | |
| `item_name` | varchar(200) | required |
| `specification` | text | required (material / spec) |
| `quantity` | integer | > 0 (`CHECK` constraint) |
| `delivery_date` | date | required-by date, not in the past when created |
| `notes` | text | optional |
| `created_at` | datetime | UTC |

**`quotes`**

| Column | Type | Rules |
| --- | --- | --- |
| `id` | integer PK | |
| `rfq_id` | integer FK → `rfqs.id` | indexed, `ON DELETE CASCADE` |
| `supplier_name` | varchar(200) | required |
| `unit_price` | Decimal (stored as TEXT) | > 0, at most 4 decimal places |
| `currency` | varchar(3) | one of INR, USD, EUR, GBP, CNY, JPY (uppercased) |
| `lead_time_days` | integer | 0–3650 (`CHECK` constraint) |
| `payment_terms` | varchar(200) | required, e.g. "Net 30" |
| `remarks` | text | optional |
| `created_at` | datetime | UTC |

Design decisions:

- **`total_price` is computed, not stored.** It is always `unit_price × rfq.quantity`, so it can't go stale if a quantity changes.
- **Money is `Decimal`, stored as TEXT.** SQLite has no exact decimal type (its NUMERIC columns are stored as floating point). A small SQLAlchemy `TypeDecorator` writes `Decimal` as text and reads it back as `Decimal`, so `0.1 × 3` is exactly `0.3`. It refuses floats outright. The UI sends prices as strings, the database stores text, the import reads cells as text, and responses return strings. No layer does float arithmetic on money.
- **Constraints are enforced in the database too.** SQLite ignores foreign keys unless `PRAGMA foreign_keys=ON` is set on each connection, which the engine does. `CHECK` constraints back up the API validation for quantity and lead time.
- **Why SQLite:** zero setup for a reviewer, and enough for this scope. Moving to Postgres means changing `DATABASE_URL` in `backend/app/db.py` and removing the two SQLite-specific connection settings in the same file (`check_same_thread` and the foreign-keys `PRAGMA`). The models and queries don't change. On Postgres, `unit_price` would naturally become a real `NUMERIC` column.

## Quote comparison logic

All comparison logic is in pure functions in `backend/app/comparison.py`, covered by unit tests.

1. **Total** = unit price × RFQ quantity, in the quote's own currency.
2. **Convert** the total into the selected comparison currency (default USD). A quote already in that currency is not converted.
3. **Rank** by (converted total ascending, lead time ascending), so a price tie goes to the faster supplier.
4. **Best quote:** every quote equal to rank 1 on both keys is marked best. True ties (same total and same lead time) all get highlighted and share the same rank (1, 1, 3).
5. **% vs best** = (converted total − best total) ÷ best total × 100. A quote with the same price as the best but a slower lead time shows `0.00%` and is not marked best.
6. **Rounding:** all comparisons use unrounded `Decimal`s. Values are rounded to 2 dp (half-up) only when written into the API response. Money is sent as JSON strings (`"128000.00"`) so nothing is lost in transit.
7. **All money math is on the backend.** The frontend never does arithmetic on money: it only formats the strings for display (Indian digit grouping for INR, e.g. ₹1,28,000.00). Sorting the table by total compares the decimal strings digit by digit.

Example from the seed data (RFQ 2, 20,000 bolts): Rajkot and Ludhiana both quote ₹6.40, so both totals are ₹1,28,000.00. Rajkot quotes 10 days and Ludhiana 14, so Rajkot is best and Ludhiana is rank 2 at `0.00%`.

## Currency conversion

- **Source:** [Frankfurter](https://frankfurter.dev), which serves the European Central Bank's daily reference rates (free, no API key). One request per comparison currency: `GET /v1/latest?base=USD&symbols=…`, with a 3 s timeout.
- **Cache:** live rates are cached in memory for 6 hours per base currency.
- **Fallback:** if the fetch fails for any reason (network, timeout, HTTP error, bad JSON, missing currency), the backend uses the bundled `backend/data/fx_fallback.json` (ECB rates as of 7 Dec 2026). The fallback is cached for only 5 minutes, so offline requests don't each wait for the timeout, and live rates come back soon after the network does.
- **Transparency:** every comparison response includes `fx: {source: "live" | "fallback", date}`. The UI shows "Live ECB rates · 7 Dec 2026 · indicative", or an amber "Offline — using bundled rates as of …" note.
- Rates are converted with `Decimal(str(rate))`, never used as floats.

## File import (CSV/XLSX)

`POST /api/rfqs/{id}/quotes/import` accepts a `.csv` (UTF-8, BOM allowed) or `.xlsx` file (first worksheet). Both formats are parsed into the same rows and validated by the same Pydantic schema as the "Add quote" form.

| Column | Required | Rule |
| --- | --- | --- |
| `supplier_name` | yes | text, up to 200 characters |
| `unit_price` | yes | number > 0, at most 4 decimal places |
| `currency` | yes | INR, USD, EUR, GBP, CNY or JPY (any case) |
| `lead_time_days` | yes | whole number, 0–3650 |
| `payment_terms` | yes | text, up to 200 characters |
| `remarks` | no | text, may be blank |

- The header row is required. Column names are case-insensitive and trimmed. A missing required column, or an unknown, duplicate or empty column name, rejects the whole file with a clear message.
- **Limits:** 1 MB, 500 data rows, at least 1 data row. Fully blank rows are skipped.
- Excel number cells are read without float noise (a cell showing `12.35` imports as exactly `12.35`).
- **All-or-nothing:** if any row is invalid, nothing is saved and the response is `422` with every error. Why: a partial import leaves the user unsure which quotes made it in, and re-importing the fixed file would create duplicates. Fix the file, upload it again, and it either imports fully or not at all.
- **Errors** use spreadsheet row numbers (the header is row 1), so they match what the user sees in Excel:

```json
{
  "message": "4 rows have errors. Nothing was imported: fix the file and upload it again.",
  "errors": [
    { "row": 3, "column": "supplier_name", "message": "This field is required" },
    { "row": 4, "column": "unit_price", "message": "Must be greater than 0" },
    { "row": 5, "column": "currency", "message": "Must be one of INR, USD, EUR, GBP, CNY, JPY" }
  ]
}
```

On success the response is `{"imported": 5}`.

**Sample files** in `/samples`:

| File | Demonstrates |
| --- | --- |
| `sample_quotes.csv` | 5 valid quotes in 5 currencies, including a quoted field containing a comma |
| `sample_quotes_with_errors.csv` | 1 valid row and 4 invalid rows (missing supplier, negative price, bad currency and lead time, too many decimals and missing payment terms), so nothing is imported |
| `sample_quotes.xlsx` | The same 5 quotes as the CSV, with numeric Excel cells. Regenerate with `backend/venv/bin/python samples/make_sample_xlsx.py` |

## API

All routes are under `/api`. Interactive docs are at http://localhost:8000/docs.

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/rfqs` | List RFQs with `quote_count`, soonest delivery date first |
| `POST` | `/api/rfqs` | Create an RFQ → `201` |
| `GET` | `/api/rfqs/{id}` | One RFQ with `quote_count` (`404` if missing) |
| `PUT` | `/api/rfqs/{id}` | Replace an RFQ's fields (same validation as create, see Assumptions for the date rule) |
| `DELETE` | `/api/rfqs/{id}` | Delete an RFQ and all its quotes → `204` |
| `POST` | `/api/rfqs/{id}/quotes` | Add a quote → `201`, includes the computed `total_price` |
| `PUT` | `/api/rfqs/{id}/quotes/{quote_id}` | Replace a quote's fields (same validation as create) |
| `DELETE` | `/api/rfqs/{id}/quotes/{quote_id}` | Delete a quote → `204` |
| `POST` | `/api/rfqs/{id}/quotes/import` | Import quotes from a multipart `file` (.csv / .xlsx) → `{"imported": n}` |
| `GET` | `/api/rfqs/{id}/comparison?currency=USD` | The RFQ, ranked quotes (`total_price`, `converted_total`, `delta_vs_best_pct`, `rank`, `is_best`), `currency` and `fx` |
| `GET` | `/api/currencies` | The allowed currency codes |

**Errors** always have the same shape: a human-readable `message`, plus `errors` with details when there are any.

```json
{ "message": "RFQ 99 not found", "errors": [] }
```

```json
{
  "message": "Please fix 2 problems and try again",
  "errors": [
    { "field": "quantity", "message": "Must be greater than 0" },
    { "field": "delivery_date", "message": "Cannot be in the past" }
  ]
}
```

`404` is for a missing RFQ or quote (including a quote that belongs to a different RFQ) and `422` for any validation problem: request fields, query parameters, or import files. Import errors use `{row, column, message}` instead of `{field, message}`.

## Assumptions

The assignment leaves these points open, so I chose:

- **One RFQ = one item.** Multi-line RFQs would be a separate "RFQ line" table.
- **"Delivery expectation" is a required-by date** and can't be in the past when the RFQ is created.
- **Quantity is a positive whole number** with no unit-of-measure field (pieces implied).
- **Lead time is in days.**
- **The tie-break is lead time:** for equal totals, the faster supplier wins. Quotes equal on both are all marked best.
- **6 currencies:** INR, USD, EUR, GBP, CNY, JPY. The comparison currency defaults to USD.
- **RFQs and quotes can be edited and deleted** (deletes ask for confirmation). Edits overwrite the previous values; there's no revision history.
- **Editing an RFQ whose delivery date has passed:** the existing date is kept as is, so other fields can still be corrected. Only *changing* the date to a past date is rejected ("Cannot be in the past").
- **Duplicate quotes from the same supplier are allowed.** A supplier may send a revised quote; the buyer can either edit the existing quote or add the revision as a second one.
- **Import supports CSV and XLSX.** PDF is not supported; see "What I'd improve" below.

## Tradeoffs

- **No Alembic:** tables are created with `metadata.create_all` on startup. That's enough for a fixed schema in a take-home; a real deployment would need migrations.
- **SQLite:** a single file with zero setup, but not meant for concurrent writes from many users. Postgres would be the production choice (see the data model notes).
- **No authentication or permissions**, as instructed.
- **Last write wins on concurrent edits.** Two people editing the same RFQ or quote will silently overwrite each other; a version column with a `409` on mismatch would fix that.
- **FX conversion is indicative.** It answers "which quote is cheapest?" using the same day's ECB reference rates for every supplier. The actual payment happens in the quote's currency at the bank's rate on the payment date, so the converted totals are labelled indicative and show their rate date.

## What I'd improve with more time

- **Extract quotes from PDFs and emails with an LLM.** Real supplier quotes arrive as unstructured PDFs and emails with varied layouts, which a table parser can't handle. An LLM could pull them into the same `QuoteCreate` schema, with a review step before saving.
- **Supplier profiles** (rating, on-time delivery history), plus weighted scoring that looks beyond price and lead time.
- **Quote revisions:** keep a supplier's price history instead of overwriting.
- **Duplicate detection on import**, e.g. warning when the same supplier, price and currency already exist.
- **Lock the FX rate at award time**, so the decision record shows the rate actually used.
- **Postgres + Alembic** migrations.
- **Pagination and search** on the RFQ list.
- **Frontend tests:** Vitest for components and formatting, Playwright for the end-to-end flows.
- **Docker Compose** for one-command setup.

## How I built this

Built with Claude Code as a coding assistant; I designed the approach, reviewed every change, and can explain any part of it.
