import type { ReactNode } from 'react'
import type { RFQ } from '../api/types'
import { formatDate, formatQuantity, formatRelativeDays } from '../lib/format'

interface RfqDetailsProps {
  rfq: RFQ
  /** Buttons shown in the card's top-right corner. */
  actions?: ReactNode
  /** Shown under the details, e.g. a delete confirmation. */
  footer?: ReactNode
}

export function RfqDetails({ rfq, actions, footer }: RfqDetailsProps) {
  return (
    <section className="card details-card" aria-label="RFQ details">
      <div className="details-layout">
        <dl className="details-grid">
          <div className="detail span-full">
            <dt className="label">Specification</dt>
            <dd>{rfq.specification}</dd>
          </div>
          <div className="detail">
            <dt className="label">Quantity</dt>
            <dd className="tabular">{formatQuantity(rfq.quantity)}</dd>
          </div>
          <div className="detail">
            <dt className="label">Required by</dt>
            <dd className="tabular">
              {formatDate(rfq.delivery_date)}
              <span className="date-relative">{formatRelativeDays(rfq.delivery_date)}</span>
            </dd>
          </div>
          <div className="detail detail--notes">
            <dt className="label">Notes</dt>
            <dd>{rfq.notes ?? <span className="muted">—</span>}</dd>
          </div>
        </dl>
        {actions && <div className="details-actions">{actions}</div>}
      </div>
      {footer}
    </section>
  )
}
