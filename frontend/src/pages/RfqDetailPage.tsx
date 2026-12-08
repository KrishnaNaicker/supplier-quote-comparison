import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import type { Comparison, CurrencyCode } from '../api/types'
import { BestQuoteCard } from '../components/BestQuoteCard'
import { ComparisonTable } from '../components/ComparisonTable'
import { FxNote } from '../components/FxNote'
import { ImportQuotes } from '../components/ImportQuotes'
import { EmptyState, ErrorPanel, Loading } from '../components/PageStatus'
import { QuoteForm } from '../components/QuoteForm'
import { RfqDetails } from '../components/RfqDetails'
import { RfqForm } from '../components/RfqForm'

const DEFAULT_CURRENCY: CurrencyCode = 'USD'

type LoadError = { status: number; message: string }

export function RfqDetailPage() {
  const { id = '' } = useParams()
  const validId = /^\d+$/.test(id)

  const [currency, setCurrency] = useState<CurrencyCode>(DEFAULT_CURRENCY)
  const [currencies, setCurrencies] = useState<CurrencyCode[]>([DEFAULT_CURRENCY])
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [error, setError] = useState<LoadError | null>(null)
  const [loading, setLoading] = useState(true)
  const [reloadKey, setReloadKey] = useState(0)

  const navigate = useNavigate()
  const [editingRfq, setEditingRfq] = useState(false)
  const [confirmingDelete, setConfirmingDelete] = useState(false)
  const [deletingRfq, setDeletingRfq] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    api
      .listCurrencies(controller.signal)
      .then(setCurrencies)
      .catch(() => {
        /* keep the default option; the comparison itself reports connectivity problems */
      })
    return () => controller.abort()
  }, [])

  // (Re)load the comparison when the RFQ, the currency or the data changes.
  // The previous result stays on screen while the next one loads.
  useEffect(() => {
    if (!validId) return
    const controller = new AbortController()
    setLoading(true)
    api
      .getComparison(id, currency, controller.signal)
      .then((data) => {
        setComparison(data)
        setError(null)
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return
        setError(
          err instanceof ApiError
            ? { status: err.status, message: err.message }
            : { status: 0, message: 'Something went wrong.' },
        )
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [id, validId, currency, reloadKey])

  if (!validId || error?.status === 404) {
    return (
      <div className="page">
        <ErrorPanel
          title="RFQ not found"
          message={error?.message ?? `RFQ ${id} not found`}
          backLink
        />
      </div>
    )
  }

  if (!comparison) {
    return (
      <div className="page">
        {error ? (
          <ErrorPanel
            title="Couldn't load this RFQ"
            message={error.message}
            backLink
            onRetry={() => setReloadKey((k) => k + 1)}
          />
        ) : (
          <Loading label="Loading RFQ…" />
        )}
      </div>
    )
  }

  const refresh = () => setReloadKey((k) => k + 1)
  const { rfq, quotes, fx } = comparison

  async function deleteRfq() {
    setDeletingRfq(true)
    setDeleteError(null)
    try {
      await api.deleteRfq(rfq.id)
      navigate('/')
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      setDeleteError(err.message)
      setDeletingRfq(false)
    }
  }

  const quoteCount = rfq.quote_count
  const deletePrompt =
    quoteCount === 0
      ? "Delete this RFQ? This can't be undone."
      : `Delete this RFQ and its ${quoteCount} ${quoteCount === 1 ? 'quote' : 'quotes'}? This can't be undone.`
  // Labels follow the data actually shown, not the select, while a new currency loads.
  const shownCurrency = comparison.currency

  return (
    <div className="page">
      <Link to="/" className="link-back">
        ← All RFQs
      </Link>

      <div className="page-header">
        <div>
          <p className="eyebrow">RFQ #{rfq.id}</p>
          <h1 className="page-title">{rfq.item_name}</h1>
        </div>
      </div>

      {editingRfq ? (
        <RfqForm
          rfq={rfq}
          onSaved={() => {
            setEditingRfq(false)
            refresh() // totals depend on the quantity
          }}
          onCancel={() => setEditingRfq(false)}
        />
      ) : (
        <RfqDetails
          rfq={rfq}
          actions={
            !confirmingDelete && (
              <>
                <button type="button" className="btn-text" onClick={() => setEditingRfq(true)}>
                  Edit
                </button>
                <button
                  type="button"
                  className="btn-text btn-text--danger"
                  onClick={() => {
                    setConfirmingDelete(true)
                    setDeleteError(null)
                  }}
                >
                  Delete RFQ
                </button>
              </>
            )
          }
          footer={
            confirmingDelete && (
              <div className="confirm-bar" role="group" aria-label="Confirm delete RFQ">
                <p className="confirm-bar-text">{deletePrompt}</p>
                {deleteError && (
                  <p className="confirm-bar-error" role="alert">
                    {deleteError}
                  </p>
                )}
                <div className="confirm-bar-buttons">
                  <button
                    type="button"
                    className="btn btn--danger"
                    onClick={deleteRfq}
                    disabled={deletingRfq}
                  >
                    {deletingRfq ? 'Deleting…' : 'Delete RFQ'}
                  </button>
                  <button
                    type="button"
                    className="btn btn--secondary"
                    onClick={() => setConfirmingDelete(false)}
                    disabled={deletingRfq}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )
          }
        />
      )}

      <section className="section" aria-labelledby="comparison-title">
        <div className="section-header">
          <div>
            <h2 className="section-title" id="comparison-title">
              Quote comparison
            </h2>
            <p className="section-subtitle">
              {quotes.length === 0
                ? 'No quotes yet'
                : `${quotes.length} ${quotes.length === 1 ? 'quote' : 'quotes'}, ranked by total price, then lead time`}
            </p>
          </div>
          <div className="toolbar">
            <label className="toolbar-field">
              <span className="label">Compare in</span>
              <select
                className="input input--compact"
                value={currency}
                onChange={(e) => setCurrency(e.target.value)}
              >
                {currencies.map((code) => (
                  <option key={code} value={code}>
                    {code}
                  </option>
                ))}
              </select>
            </label>
            <FxNote fx={fx} />
          </div>
        </div>

        {error && (
          <ErrorPanel
            title="Couldn't refresh the comparison"
            message={error.message}
            onRetry={() => setReloadKey((k) => k + 1)}
          />
        )}

        <div className={loading ? 'comparison is-refreshing' : 'comparison'} aria-busy={loading}>
          {quotes.length === 0 ? (
            <EmptyState title="No quotes yet">
              <p>Add supplier quotes below, one at a time or by importing a CSV or Excel file.</p>
            </EmptyState>
          ) : (
            <>
              <BestQuoteCard quotes={quotes} currency={shownCurrency} />
              <ComparisonTable
                rfqId={rfq.id}
                quotes={quotes}
                currency={shownCurrency}
                currencies={currencies}
                onChanged={refresh}
              />
            </>
          )}
        </div>
      </section>

      <div className="forms-row">
        <QuoteForm
          rfqId={rfq.id}
          currencies={currencies}
          defaultCurrency={DEFAULT_CURRENCY}
          onSaved={refresh}
        />
        <ImportQuotes rfqId={rfq.id} onImported={refresh} />
      </div>
    </div>
  )
}
