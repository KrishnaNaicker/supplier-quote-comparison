// Mirrors the backend's JSON responses exactly (see backend/app/schemas.py).
// Money and percentages arrive as decimal strings, e.g. "128000.00". Never do
// arithmetic on them here: the backend already computed totals, conversion,
// rank, delta and is_best. The frontend only formats them for display.

/** ISO 4217 code, one of GET /api/currencies. */
export type CurrencyCode = string

/** Decimal number serialised as a string, e.g. "12.5000" or "-0.75". */
export type DecimalString = string

/** Calendar date, YYYY-MM-DD. */
export type ISODate = string

/** UTC timestamp, ISO 8601. */
export type ISODateTime = string

export interface RFQ {
  id: number
  item_name: string
  specification: string
  quantity: number
  delivery_date: ISODate
  notes: string | null
  created_at: ISODateTime
  quote_count: number
}

export interface Quote {
  id: number
  rfq_id: number
  supplier_name: string
  unit_price: DecimalString
  currency: CurrencyCode
  lead_time_days: number
  payment_terms: string
  remarks: string | null
  created_at: ISODateTime
  /** unit_price x RFQ quantity, in the quote's own currency, 2 dp. */
  total_price: DecimalString
}

export interface ComparedQuote extends Quote {
  /** total_price converted to the comparison currency, 2 dp. */
  converted_total: DecimalString
  /** % above the best converted total, 2 dp ("0.00" for the best). */
  delta_vs_best_pct: DecimalString
  /** Competition ranking: tied quotes share a rank (1, 1, 3). */
  rank: number
  is_best: boolean
}

export interface FxInfo {
  source: 'live' | 'fallback'
  date: ISODate
}

export interface Comparison {
  rfq: RFQ
  currency: CurrencyCode
  fx: FxInfo
  /** Sorted best-first. */
  quotes: ComparedQuote[]
}

export interface ImportResult {
  imported: number
}

// ---------- Requests ----------

export interface RFQCreate {
  item_name: string
  specification: string
  quantity: number
  delivery_date: ISODate
  notes: string | null
}

export interface QuoteCreate {
  supplier_name: string
  /** Sent as a string so no precision is lost. */
  unit_price: DecimalString
  currency: CurrencyCode
  lead_time_days: number
  payment_terms: string
  remarks: string | null
}

// ---------- Errors ----------

/** A request-body validation problem: which field, and what is wrong. */
export interface FieldErrorDetail {
  field: string
  message: string
}

/** A file-import problem, with spreadsheet row number (header = row 1). */
export interface RowErrorDetail {
  row: number
  column: string | null
  message: string
}

/** Every non-2xx response body from the backend has this shape. */
export interface ApiErrorBody {
  message: string
  errors: Array<FieldErrorDetail | RowErrorDetail>
}
