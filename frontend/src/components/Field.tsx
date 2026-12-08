import type { ReactNode } from 'react'
import { FieldError } from './FieldError'

interface FieldProps {
  label: string
  htmlFor: string
  error?: string
  optional?: boolean
  className?: string
  children: ReactNode
}

/** Label + control + inline error. The control should set aria-invalid/aria-describedby via fieldA11y(). */
export function Field({ label, htmlFor, error, optional, className, children }: FieldProps) {
  return (
    <div className={['field', className].filter(Boolean).join(' ')}>
      <label className="label" htmlFor={htmlFor}>
        {label}
        {optional && <span className="label-optional">Optional</span>}
      </label>
      {children}
      <FieldError id={`${htmlFor}-error`} message={error} />
    </div>
  )
}

export function fieldA11y(id: string, error: string | undefined) {
  return {
    id,
    'aria-invalid': error ? true : undefined,
    'aria-describedby': error ? `${id}-error` : undefined,
  }
}
