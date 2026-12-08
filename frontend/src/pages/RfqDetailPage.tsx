import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import type { Comparison, CurrencyCode } from '../api/types'
import { BestQuoteCard } from '../components/BestQuoteCard'
import { ComparisonTable } from '../components/ComparisonTable'
import { FxNote } from '../components/FxNote'
import { ImportQuotes } from '../components/ImportQuotes'
import { EmptyState, ErrorPanel, Loading } from '../components/PageStatus'
import { QuoteForm } from '../components/QuoteForm'
import { RfqDetails } from '../components/RfqDetails'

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

      <RfqDetails rfq={rfq} />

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
              <ComparisonTable quotes={quotes} currency={shownCurrency} />
            </>
          )}
        </div>
      </section>

      <div className="forms-row">
        <QuoteForm
          rfqId={rfq.id}
          currencies={currencies}
          defaultCurrency={DEFAULT_CURRENCY}
          onAdded={refresh}
        />
        <ImportQuotes rfqId={rfq.id} onImported={refresh} />
      </div>
    </div>
  )
}
