import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, api } from '../api/client'
import type { ComparedQuote, CurrencyCode } from '../api/types'
import { formatDeltaPct, formatLeadTime, formatMoney, formatUnitPrice } from '../lib/format'
import { QuoteForm } from './QuoteForm'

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

const COLUMN_COUNT = 10

interface ComparisonTableProps {
  rfqId: number
  quotes: ComparedQuote[] // already ranked best-first by the backend
  currency: CurrencyCode
  currencies: CurrencyCode[]
  /** Called after a quote was edited or deleted, to refetch the comparison. */
  onChanged: () => void
}

export function ComparisonTable({ rfqId, quotes, currency, currencies, onChanged }: ComparisonTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>('rank')
  const [sortDir, setSortDir] = useState<SortDir>('asc')
  // At most one row is being edited or confirming a delete at a time.
  const [editingId, setEditingId] = useState<number | null>(null)
  const [confirmingId, setConfirmingId] = useState<number | null>(null)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [deleteError, setDeleteError] = useState<{ id: number; message: string } | null>(null)
  const cancelDeleteRef = useRef<HTMLButtonElement>(null)

  // Put focus on Cancel (the safe choice) when a delete confirmation opens, without
  // scrolling a horizontally scrolled table on narrow screens.
  useEffect(() => {
    if (confirmingId !== null) cancelDeleteRef.current?.focus({ preventScroll: true })
  }, [confirmingId])

  function startEdit(id: number) {
    setEditingId(id)
    setConfirmingId(null)
    setDeleteError(null)
  }

  function startDelete(id: number) {
    setConfirmingId(id)
    setEditingId(null)
    setDeleteError(null)
  }

  async function confirmDelete(id: number) {
    setDeletingId(id)
    setDeleteError(null)
    try {
      await api.deleteQuote(rfqId, id)
      setConfirmingId(null)
      onChanged()
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      setDeleteError({ id, message: error.message })
    } finally {
      setDeletingId(null)
    }
  }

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
              <th scope="col" className="cell-actions">
                <span className="visually-hidden">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((quote) => {
              const converted = quote.currency !== currency
              const busy = deletingId !== null
              const confirming = confirmingId === quote.id
              return (
                <Fragment key={quote.id}>
                  <tr className={quote.is_best ? 'row--best' : undefined}>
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
                    <td className="cell-actions">
                      <span className="row-actions">
                        <button
                          type="button"
                          className="btn-text"
                          onClick={() => startEdit(quote.id)}
                          disabled={busy || editingId === quote.id}
                          aria-label={`Edit quote from ${quote.supplier_name}`}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className={`btn-text btn-text--danger${confirming ? ' is-active' : ''}`}
                          onClick={() => startDelete(quote.id)}
                          disabled={busy || confirming}
                          aria-label={`Delete quote from ${quote.supplier_name}`}
                        >
                          Delete
                        </button>
                      </span>
                    </td>
                  </tr>
                  {confirming && (
                    <tr className="row-inline">
                      <td colSpan={COLUMN_COUNT}>
                        <div
                          className="confirm-bar confirm-bar--inline"
                          role="group"
                          aria-label={`Confirm delete quote from ${quote.supplier_name}`}
                        >
                          <p className="confirm-bar-text">
                            Delete the quote from <strong>{quote.supplier_name}</strong>? This can't be undone.
                          </p>
                          {deleteError?.id === quote.id && (
                            <p className="confirm-bar-error" role="alert">
                              {deleteError.message}
                            </p>
                          )}
                          <div className="confirm-bar-buttons">
                            <button
                              type="button"
                              className="btn btn--danger"
                              onClick={() => confirmDelete(quote.id)}
                              disabled={busy}
                            >
                              {deletingId === quote.id ? 'Deleting…' : 'Delete quote'}
                            </button>
                            <button
                              type="button"
                              className="btn btn--secondary"
                              ref={cancelDeleteRef}
                              onClick={() => setConfirmingId(null)}
                              disabled={busy}
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                  {editingId === quote.id && (
                    <tr className="row-inline">
                      <td colSpan={COLUMN_COUNT}>
                        <QuoteForm
                          rfqId={rfqId}
                          currencies={currencies}
                          defaultCurrency={quote.currency}
                          quote={quote}
                          onSaved={() => {
                            setEditingId(null)
                            onChanged()
                          }}
                          onCancel={() => setEditingId(null)}
                        />
                      </td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
