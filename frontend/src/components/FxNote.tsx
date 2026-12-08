import type { FxInfo } from '../api/types'
import { formatDate } from '../lib/format'

export function FxNote({ fx }: { fx: FxInfo }) {
  if (fx.source === 'fallback') {
    return (
      <p className="fx-note fx-note--fallback" role="status">
        Offline — using bundled rates as of {formatDate(fx.date)}
      </p>
    )
  }
  return <p className="fx-note">Live ECB rates · {formatDate(fx.date)} · indicative</p>
}
