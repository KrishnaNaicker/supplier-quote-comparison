import { useMemo, useState } from 'react'
import type { ComparedQuote, CurrencyCode } from '../api/types'
import { formatDeltaPct, formatLeadTime, formatMoney, formatUnitPrice } from '../lib/format'

type SortKey = 'rank' | 'supplier' | 'converted' | 'lead'
type SortDir = 'asc' | 'desc'

/**
 * Orders two non-negative decimal strings ("1234.50" vs "999.99") by comparing
 * digits, so money is never turned into a float.
 */
function compareDecimalStrings(a: string, b: string): number {
  const [aInt = '0', aFrac = ''] = a.replace(/^0+(?=\d)/, '').split('.')
  const [bInt = '0', bFrac = ''] = b.replace(/^0+(?=\d)/, '').split('.')
  if (aInt.length !== bInt.length) return aInt.length - bInt.length
  if (aInt !== bInt) return aInt < bInt ? -1 : 1
  const width = Math.max(aFrac.length, bFrac.length)
  const af = aFrac.padEnd(width, '0')
  const bf = bFrac.padEnd(width, '0')
  return af === bf ? 0 : af < bf ? -1 : 1
}

const comparators: Record<SortKey, (a: ComparedQuote, b: ComparedQuote) => number> = {
  rank: (a, b) => a.rank - b.rank,
  supplier: (a, b) => a.supplier_name.localeCompare(b.supplier_name, undefined, { sensitivity: 'base' }),
  converted: (a, b) => compareDecimalStrings(a.converted_total, b.converted_total),
  lead: (a, b) => a.lead_time_days - b.lead_time_days,
}

interface ComparisonTableProps {
  quotes: ComparedQuote[] // already ranked best-first by the backend
  currency: CurrencyCode
}

export function ComparisonTable({ quotes, currency }: ComparisonTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>('rank')
  const [sortDir, setSortDir] = useState<SortDir>('asc')

  const sorted = useMemo(() => {
    const direction = sortDir === 'asc' ? 1 : -1
    // Ties fall back to the backend's ranking order (Array.sort is stable).
    return [...quotes].sort((a, b) => direction * comparators[sortKey](a, b))
  }, [quotes, sortKey, sortDir])

  function toggleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortKey(key)
      setSortDir('asc')
    }
  }

  // A plain render helper (not a component) so headers aren't remounted and keep focus.
  function sortHeader(k: SortKey, label: string, numeric = false) {
    const active = sortKey === k
    return (
      <th
        key={k}
        scope="col"
        className={numeric ? 'num' : undefined}
        aria-sort={active ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
      >
        <button type="button" className={`sort-btn${active ? ' is-active' : ''}`} onClick={() => toggleSort(k)}>
          {label}
          <span className="sort-indicator" aria-hidden="true">
            {active ? (sortDir === 'asc' ? '↑' : '↓') : '↕'}
          </span>
        </button>
      </th>
    )
  }

  return (
    <div className="card table-card">
      <div className="table-scroll">
        <table className="table table--compare">
          <thead>
            <tr>
              {sortHeader('rank', 'Rank', true)}
              {sortHeader('supplier', 'Supplier')}
              <th scope="col" className="num">Unit price</th>
              <th scope="col" className="num">Total</th>
              {sortHeader('converted', `Total in ${currency}`, true)}
              <th scope="col" className="num">vs best</th>
              {sortHeader('lead', 'Lead time', true)}
              <th scope="col">Payment terms</th>
              <th scope="col">Remarks</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((quote) => {
              const converted = quote.currency !== currency
              return (
                <tr key={quote.id} className={quote.is_best ? 'row--best' : undefined}>
                  <td className="num cell-rank">{quote.rank}</td>
                  <td className="cell-supplier">
                    <span className="supplier-name">{quote.supplier_name}</span>
                    {quote.is_best && <span className="badge badge--best">Best</span>}
                  </td>
                  <td className="num">
                    {formatUnitPrice(quote.unit_price, quote.currency)}
                  </td>
                  <td className="num">{formatMoney(quote.total_price, quote.currency)}</td>
                  <td className="num cell-converted">
                    <span className="converted-total">{formatMoney(quote.converted_total, currency)}</span>
                    {converted && (
                      <span className="original-total">
                        from {formatMoney(quote.total_price, quote.currency)}
                      </span>
                    )}
                  </td>
                  <td className="num cell-delta">{formatDeltaPct(quote.delta_vs_best_pct, quote.is_best)}</td>
                  <td className="num">{formatLeadTime(quote.lead_time_days)}</td>
                  <td className="cell-terms">{quote.payment_terms}</td>
                  <td className="cell-remarks">{quote.remarks ?? <span className="muted">—</span>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
