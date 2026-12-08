import type { ComparedQuote, CurrencyCode } from '../api/types'
import { formatLeadTime, formatMoney } from '../lib/format'

interface BestQuoteCardProps {
  quotes: ComparedQuote[]
  currency: CurrencyCode
}

/** Highlights the quote(s) the backend marked is_best. Several = an exact tie. */
export function BestQuoteCard({ quotes, currency }: BestQuoteCardProps) {
  const best = quotes.filter((q) => q.is_best)
  if (best.length === 0) return null
  const tied = best.length > 1

  return (
    <section className="best-card" aria-label="Best quote">
      <p className="best-card-label">
        {tied ? `Best quote — ${best.length}-way tie` : 'Best quote'}
      </p>
      <div className="best-card-list">
        {best.map((quote) => (
          <div key={quote.id} className="best-card-item">
            <p className="best-card-supplier">{quote.supplier_name}</p>
            <p className="best-card-total">{formatMoney(quote.converted_total, currency)}</p>
            <p className="best-card-meta">
              {formatLeadTime(quote.lead_time_days)} lead time · {quote.payment_terms}
            </p>
          </div>
        ))}
      </div>
      {tied && (
        <p className="best-card-note">
          Same total and lead time. Compare payment terms and remarks to decide.
        </p>
      )}
    </section>
  )
}
