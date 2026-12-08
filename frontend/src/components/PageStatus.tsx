import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return (
    <p className="loading" role="status">
      {label}
    </p>
  )
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty-state">
      <p className="empty-state-title">{title}</p>
      {children && <div className="empty-state-body">{children}</div>}
    </div>
  )
}

interface ErrorPanelProps {
  title: string
  message: string
  backLink?: boolean
  onRetry?: () => void
}

export function ErrorPanel({ title, message, backLink, onRetry }: ErrorPanelProps) {
  return (
    <div className="error-panel" role="alert">
      <p className="error-panel-title">{title}</p>
      <p className="error-panel-message">{message}</p>
      <div className="error-panel-actions">
        {onRetry && (
          <button type="button" className="btn btn--secondary" onClick={onRetry}>
            Try again
          </button>
        )}
        {backLink && (
          <Link to="/" className="link-back">
            ← Back to all RFQs
          </Link>
        )}
      </div>
    </div>
  )
}
