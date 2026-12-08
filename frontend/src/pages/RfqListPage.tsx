import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, api } from '../api/client'
import type { RFQ } from '../api/types'
import { EmptyState, ErrorPanel, Loading } from '../components/PageStatus'
import { RfqForm } from '../components/RfqForm'
import { formatDate, formatQuantity, formatRelativeDays } from '../lib/format'

type State =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; rfqs: RFQ[] }

export function RfqListPage() {
  const navigate = useNavigate()
  const [state, setState] = useState<State>({ status: 'loading' })
  const [showForm, setShowForm] = useState(false)

  const load = useCallback((signal?: AbortSignal) => {
    setState({ status: 'loading' })
    api
      .listRfqs(signal)
      .then((rfqs) => setState({ status: 'ready', rfqs }))
      .catch((error: unknown) => {
        if (signal?.aborted) return
        setState({
          status: 'error',
          message: error instanceof ApiError ? error.message : 'Something went wrong.',
        })
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  const isEmpty = state.status === 'ready' && state.rfqs.length === 0

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Requests for quotation</h1>
          {state.status === 'ready' && !isEmpty && (
            <p className="page-subtitle">
              {state.rfqs.length} {state.rfqs.length === 1 ? 'RFQ' : 'RFQs'}, soonest required
              delivery first.
            </p>
          )}
        </div>
        {!showForm && !isEmpty && (
          <button type="button" className="btn btn--primary" onClick={() => setShowForm(true)}>
            New RFQ
          </button>
        )}
      </div>

      {showForm && (
        <RfqForm
          onCreated={(rfq) => navigate(`/rfqs/${rfq.id}`)}
          onCancel={() => setShowForm(false)}
        />
      )}

      {state.status === 'loading' && <Loading label="Loading RFQs…" />}
      {state.status === 'error' && (
        <ErrorPanel title="Couldn't load RFQs" message={state.message} onRetry={() => load()} />
      )}
      {isEmpty && (
        <EmptyState title="No RFQs yet">
          <p>Create an RFQ for an item you need, then add supplier quotes to compare them.</p>
          {!showForm && (
            <button type="button" className="btn btn--primary" onClick={() => setShowForm(true)}>
              New RFQ
            </button>
          )}
        </EmptyState>
      )}
      {state.status === 'ready' && state.rfqs.length > 0 && (
        <RfqTable rfqs={state.rfqs} onOpen={(id) => navigate(`/rfqs/${id}`)} />
      )}
    </div>
  )
}

function RfqTable({ rfqs, onOpen }: { rfqs: RFQ[]; onOpen: (id: number) => void }) {
  return (
    <div className="card table-card">
      <div className="table-scroll">
        <table className="table table--rfqs">
          <thead>
            <tr>
              <th scope="col">Item</th>
              <th scope="col">Specification</th>
              <th scope="col" className="num">Quantity</th>
              <th scope="col">Required by</th>
              <th scope="col" className="num">Quotes</th>
            </tr>
          </thead>
          <tbody>
            {rfqs.map((rfq) => (
              <tr key={rfq.id} className="row-link" onClick={() => onOpen(rfq.id)}>
                <td className="cell-item">
                  {/* The link keeps rows keyboard- and middle-click-accessible. */}
                  <Link to={`/rfqs/${rfq.id}`} onClick={(e) => e.stopPropagation()}>
                    {rfq.item_name}
                  </Link>
                </td>
                <td className="cell-spec">
                  <span className="truncate" title={rfq.specification}>
                    {rfq.specification}
                  </span>
                </td>
                <td className="num">{formatQuantity(rfq.quantity)}</td>
                <td className="cell-date">
                  {formatDate(rfq.delivery_date)}
                  <span className="date-relative">{formatRelativeDays(rfq.delivery_date)}</span>
                </td>
                <td className="num">{rfq.quote_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
