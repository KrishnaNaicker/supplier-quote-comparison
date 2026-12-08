import type { ReactNode } from 'react'

interface AlertProps {
  tone: 'danger' | 'warn' | 'success'
  title?: string
  children?: ReactNode
}

export function Alert({ tone, title, children }: AlertProps) {
  return (
    <div className={`alert alert--${tone}`} role={tone === 'success' ? 'status' : 'alert'}>
      {title && <p className="alert-title">{title}</p>}
      {children}
    </div>
  )
}
