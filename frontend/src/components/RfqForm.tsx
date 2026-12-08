import { type FormEvent, useState } from 'react'
import { ApiError, api } from '../api/client'
import type { RFQ } from '../api/types'
import { todayISO } from '../lib/format'
import { Alert } from './Alert'
import { Field, fieldA11y } from './Field'

type Values = {
  item_name: string
  specification: string
  quantity: string
  delivery_date: string
  notes: string
}
type Errors = Partial<Record<keyof Values, string>>

const EMPTY: Values = { item_name: '', specification: '', quantity: '', delivery_date: '', notes: '' }

function valuesFrom(rfq: RFQ): Values {
  return {
    item_name: rfq.item_name,
    specification: rfq.specification,
    quantity: String(rfq.quantity),
    delivery_date: rfq.delivery_date,
    notes: rfq.notes ?? '',
  }
}

/**
 * Light checks to save an obvious round trip; the backend remains the source of truth.
 * When editing, an unchanged date may already be in the past (only a new past date is rejected).
 */
function validate(values: Values, originalDate?: string): Errors {
  const errors: Errors = {}
  if (!values.item_name.trim()) errors.item_name = 'This field is required'
  if (!values.specification.trim()) errors.specification = 'This field is required'
  if (!values.quantity.trim()) errors.quantity = 'This field is required'
  else if (!/^\d+$/.test(values.quantity.trim()) || Number(values.quantity) < 1)
    errors.quantity = 'Must be a whole number, 1 or more'
  if (!values.delivery_date) errors.delivery_date = 'This field is required'
  else if (values.delivery_date !== originalDate && values.delivery_date < todayISO())
    errors.delivery_date = 'Cannot be in the past'
  return errors
}

function problemsMessage(count: number): string {
  return `Please fix ${count} ${count === 1 ? 'problem' : 'problems'} and try again`
}

interface RfqFormProps {
  /** Edit this RFQ; omit to create a new one. */
  rfq?: RFQ
  onSaved: (rfq: RFQ) => void
  onCancel: () => void
}

export function RfqForm({ rfq, onSaved, onCancel }: RfqFormProps) {
  const editing = rfq !== undefined
  const [values, setValues] = useState<Values>(() => (rfq ? valuesFrom(rfq) : EMPTY))
  const [errors, setErrors] = useState<Errors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  // The date picker allows keeping an existing past date while editing.
  const today = todayISO()
  const minDate = rfq && rfq.delivery_date < today ? rfq.delivery_date : today

  function update<K extends keyof Values>(key: K, value: string) {
    setValues((v) => ({ ...v, [key]: value }))
    if (errors[key]) setErrors((e) => ({ ...e, [key]: undefined }))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const clientErrors = validate(values, rfq?.delivery_date)
    const count = Object.keys(clientErrors).length
    if (count > 0) {
      setErrors(clientErrors)
      setFormError(problemsMessage(count))
      return
    }

    setSubmitting(true)
    setFormError(null)
    const payload = {
      item_name: values.item_name.trim(),
      specification: values.specification.trim(),
      quantity: Number(values.quantity),
      delivery_date: values.delivery_date,
      notes: values.notes.trim() || null,
    }
    try {
      const saved = rfq ? await api.updateRfq(rfq.id, payload) : await api.createRfq(payload)
      onSaved(saved)
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      setFormError(error.message)
      setErrors(error.fieldErrors as Errors)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form className="card form-card" onSubmit={handleSubmit} noValidate>
      <div className="card-header">
        <h2 className="section-title">{editing ? 'Edit RFQ' : 'New RFQ'}</h2>
      </div>
      {formError && <Alert tone="danger" title={formError} />}

      <div className="form-grid">
        <Field label="Item name" htmlFor="rfq-item_name" error={errors.item_name} className="span-2">
          <input
            className="input"
            {...fieldA11y('rfq-item_name', errors.item_name)}
            value={values.item_name}
            maxLength={200}
            onChange={(e) => update('item_name', e.target.value)}
            placeholder="e.g. CNC-machined aluminium bracket"
            autoFocus
          />
        </Field>
        <Field label="Quantity" htmlFor="rfq-quantity" error={errors.quantity}>
          <input
            className="input input--numeric"
            {...fieldA11y('rfq-quantity', errors.quantity)}
            type="number"
            inputMode="numeric"
            min={1}
            step={1}
            value={values.quantity}
            onChange={(e) => update('quantity', e.target.value)}
          />
        </Field>
        <Field label="Required by" htmlFor="rfq-delivery_date" error={errors.delivery_date}>
          <input
            className="input"
            {...fieldA11y('rfq-delivery_date', errors.delivery_date)}
            type="date"
            min={minDate}
            value={values.delivery_date}
            onChange={(e) => update('delivery_date', e.target.value)}
          />
        </Field>
        <Field
          label="Specification"
          htmlFor="rfq-specification"
          error={errors.specification}
          className="span-full"
        >
          <textarea
            className="input textarea"
            {...fieldA11y('rfq-specification', errors.specification)}
            rows={3}
            value={values.specification}
            onChange={(e) => update('specification', e.target.value)}
            placeholder="Material, grade, finish, tolerances, drawing reference"
          />
        </Field>
        <Field label="Notes" htmlFor="rfq-notes" error={errors.notes} optional className="span-full">
          <textarea
            className="input textarea"
            {...fieldA11y('rfq-notes', errors.notes)}
            rows={2}
            value={values.notes}
            onChange={(e) => update('notes', e.target.value)}
          />
        </Field>
      </div>

      <div className="form-actions">
        <button type="submit" className="btn btn--primary" disabled={submitting}>
          {editing ? (submitting ? 'Saving…' : 'Save changes') : submitting ? 'Creating…' : 'Create RFQ'}
        </button>
        <button type="button" className="btn btn--secondary" onClick={onCancel} disabled={submitting}>
          Cancel
        </button>
      </div>
    </form>
  )
}
