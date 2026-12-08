import type { RFQ } from '../api/types'
import { formatDate, formatQuantity, formatRelativeDays } from '../lib/format'

export function RfqDetails({ rfq }: { rfq: RFQ }) {
  return (
    <section className="card details-card" aria-label="RFQ details">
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
    </section>
  )
}
