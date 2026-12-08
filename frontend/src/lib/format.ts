// Display formatting only. Money values are decimal strings from the backend
// and are passed straight to Intl.NumberFormat: no arithmetic, no parseFloat.

import type { CurrencyCode, DecimalString, ISODate } from '../api/types'

/** Intl accepts numeric strings and formats them exactly. */
type NumericString = `${number}`

const moneyFormatters = new Map<string, Intl.NumberFormat>()

function moneyFormatter(currency: CurrencyCode, maxFractionDigits?: number): Intl.NumberFormat {
  const key = `${currency}:${maxFractionDigits ?? ''}`
  let formatter = moneyFormatters.get(key)
  if (!formatter) {
    // en-IN groups rupees as lakhs/crores (₹1,28,000.00); en-US for everything else.
    formatter = new Intl.NumberFormat(currency === 'INR' ? 'en-IN' : 'en-US', {
      style: 'currency',
      currency,
      ...(maxFractionDigits === undefined ? {} : { maximumFractionDigits: maxFractionDigits }),
    })
    moneyFormatters.set(key, formatter)
  }
  return formatter
}

/** Totals: the currency's usual decimals, e.g. "$1,234.50", "₹1,28,000.00". */
export function formatMoney(amount: DecimalString, currency: CurrencyCode): string {
  return moneyFormatter(currency).format(amount as NumericString)
}

/** Unit prices keep up to 4 decimals, since that is what suppliers quote. */
export function formatUnitPrice(amount: DecimalString, currency: CurrencyCode): string {
  return moneyFormatter(currency, 4).format(amount as NumericString)
}

/** "+7.03%" above best, "0.00%" for same price but slower, "—" for the best quote. */
export function formatDeltaPct(pct: DecimalString, isBest: boolean): string {
  if (isBest) return '—'
  const isZero = /^-?0*(\.0*)?$/.test(pct)
  if (isZero) return '0.00%'
  return `${pct.startsWith('-') ? '' : '+'}${pct}%`
}

const integerFormatter = new Intl.NumberFormat('en-US')

export function formatQuantity(quantity: number): string {
  return integerFormatter.format(quantity)
}

export function formatLeadTime(days: number): string {
  return `${integerFormatter.format(days)} ${days === 1 ? 'day' : 'days'}`
}

/** Parse YYYY-MM-DD as a local calendar date (new Date('2027-01-07') would be UTC). */
function parseISODate(iso: ISODate): Date {
  const [year = 0, month = 1, day = 1] = iso.split('-').map(Number)
  return new Date(year, month - 1, day)
}

const dateFormatter = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})

/** "7 Jan 2027" */
export function formatDate(iso: ISODate): string {
  return dateFormatter.format(parseISODate(iso))
}

const relativeFormatter = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
const MS_PER_DAY = 24 * 60 * 60 * 1000

/** "in 30 days", "tomorrow", "today", "3 days ago" */
export function formatRelativeDays(iso: ISODate, today: Date = new Date()): string {
  const target = parseISODate(iso)
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate())
  const days = Math.round((target.getTime() - start.getTime()) / MS_PER_DAY)
  return relativeFormatter.format(days, 'day')
}

/** Today's local date as YYYY-MM-DD, for <input type="date" min>. */
export function todayISO(today: Date = new Date()): ISODate {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`
}
