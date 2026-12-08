import { type FormEvent, useEffect, useRef, useState } from 'react'
import { ApiError, api } from '../api/client'
import type { CurrencyCode, Quote } from '../api/types'
import { Alert } from './Alert'
import { Field, fieldA11y } from './Field'

type Values = {
  supplier_name: string
  unit_price: string
  currency: CurrencyCode
  lead_time_days: string
  payment_terms: string
  remarks: string
}
type Errors = Partial<Record<keyof Values, string>>

function emptyValues(currency: CurrencyCode): Values {
  return {
    supplier_name: '',
    unit_price: '',
    currency,
    lead_time_days: '',
    payment_terms: '',
    remarks: '',
  }
}

function valuesFrom(quote: Quote): Values {
  return {
    supplier_name: quote.supplier_name,
    unit_price: quote.unit_price, // already a decimal string
    currency: quote.currency,
    lead_time_days: String(quote.lead_time_days),
    payment_terms: quote.payment_terms,
    remarks: quote.remarks ?? '',
  }
}

/** Light checks only; the backend validates everything (price format, decimals, ranges). */
function validate(values: Values): Errors {
  const errors: Errors = {}
  if (!values.supplier_name.trim()) errors.supplier_name = 'This field is required'
  if (!values.unit_price.trim()) errors.unit_price = 'This field is required'
  if (!values.lead_time_days.trim()) errors.lead_time_days = 'This field is required'
  else if (!/^\d+$/.test(values.lead_time_days.trim()))
    errors.lead_time_days = 'Must be a whole number, 0 or more'
  if (!values.payment_terms.trim()) errors.payment_terms = 'This field is required'
  return errors
}

interface QuoteFormProps {
  rfqId: number
  currencies: CurrencyCode[]
  defaultCurrency: CurrencyCode
  /** Edit this quote (rendered inline under its table row); omit to add a new one. */
  quote?: Quote
  onSaved: () => void
  onCancel?: () => void
}

export function QuoteForm({ rfqId, currencies, defaultCurrency, quote, onSaved, onCancel }: QuoteFormProps) {
  const editing = quote !== undefined
  const supplierRef = useRef<HTMLInputElement>(null)

  // Focus the first field when editing inline. preventScroll keeps a horizontally
  // scrolled comparison table (narrow screens) from jumping sideways.
  useEffect(() => {
    if (editing) supplierRef.current?.focus({ preventScroll: true })
  }, [editing])
  // Unique ids: an edit form can be open in the table while the add form is on the page.
  const idPrefix = editing ? `quote-${quote.id}` : 'quote-new'
  const [values, setValues] = useState<Values>(() =>
    quote ? valuesFrom(quote) : emptyValues(defaultCurrency),
  )
  const [errors, setErrors] = useState<Errors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [added, setAdded] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const id = (field: keyof Values) => `${idPrefix}-${field}`

  function update<K extends keyof Values>(key: K, value: string) {
    setValues((v) => ({ ...v, [key]: value }))
    setAdded(null)
    if (errors[key]) setErrors((e) => ({ ...e, [key]: undefined }))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setAdded(null)
    const clientErrors = validate(values)
    const count = Object.keys(clientErrors).length
    if (count > 0) {
      setErrors(clientErrors)
      setFormError(`Please fix ${count} ${count === 1 ? 'problem' : 'problems'} and try again`)
      return
    }

    setSubmitting(true)
    setFormError(null)
    const payload = {
      supplier_name: values.supplier_name.trim(),
      unit_price: values.unit_price.trim(), // stays a string: no float rounding
      currency: values.currency,
      lead_time_days: Number(values.lead_time_days),
      payment_terms: values.payment_terms.trim(),
      remarks: values.remarks.trim() || null,
    }
    try {
      if (quote) {
        await api.updateQuote(rfqId, quote.id, payload)
      } else {
        const created = await api.createQuote(rfqId, payload)
        // Clear the form but keep the chosen currency for the next quote.
        setValues(emptyValues(values.currency))
        setErrors({})
        setAdded(`Added quote from ${created.supplier_name}.`)
      }
      onSaved()
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      setFormError(error.message)
      setErrors(error.fieldErrors as Errors)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form
      className={editing ? 'form-card form-card--inline' : 'card form-card'}
      onSubmit={handleSubmit}
      noValidate
      aria-label={editing ? `Edit quote from ${quote.supplier_name}` : undefined}
    >
      <div className="card-header">
        <h2 className="section-title">{editing ? `Edit quote from ${quote.supplier_name}` : 'Add quote'}</h2>
        {!editing && (
          <p className="section-subtitle">Enter the supplier's unit price; the total is calculated for you.</p>
        )}
      </div>
      {formError && <Alert tone="danger" title={formError} />}
      {added && <Alert tone="success" title={added} />}

      <div className="form-grid">
        <Field label="Supplier" htmlFor={id('supplier_name')} error={errors.supplier_name} className="span-2">
          <input
            className="input"
            {...fieldA11y(id('supplier_name'), errors.supplier_name)}
            value={values.supplier_name}
            maxLength={200}
            onChange={(e) => update('supplier_name', e.target.value)}
            ref={supplierRef}
          />
        </Field>
        <Field label="Unit price" htmlFor={id('unit_price')} error={errors.unit_price}>
          <input
            className="input input--numeric"
            {...fieldA11y(id('unit_price'), errors.unit_price)}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0.00"
            value={values.unit_price}
            onChange={(e) => update('unit_price', e.target.value)}
          />
        </Field>
        <Field label="Currency" htmlFor={id('currency')} error={errors.currency}>
          <select
            className="input mono"
            {...fieldA11y(id('currency'), errors.currency)}
            value={values.currency}
            onChange={(e) => update('currency', e.target.value)}
          >
            {currencies.map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Lead time (days)" htmlFor={id('lead_time_days')} error={errors.lead_time_days}>
          <input
            className="input input--numeric"
            {...fieldA11y(id('lead_time_days'), errors.lead_time_days)}
            type="number"
            inputMode="numeric"
            min={0}
            step={1}
            value={values.lead_time_days}
            onChange={(e) => update('lead_time_days', e.target.value)}
          />
        </Field>
        <Field label="Payment terms" htmlFor={id('payment_terms')} error={errors.payment_terms} className="span-3">
          <input
            className="input"
            {...fieldA11y(id('payment_terms'), errors.payment_terms)}
            maxLength={200}
            placeholder="e.g. Net 30"
            value={values.payment_terms}
            onChange={(e) => update('payment_terms', e.target.value)}
          />
        </Field>
        <Field label="Remarks" htmlFor={id('remarks')} error={errors.remarks} optional className="span-full">
          <textarea
            className="input textarea"
            {...fieldA11y(id('remarks'), errors.remarks)}
            rows={2}
            value={values.remarks}
            onChange={(e) => update('remarks', e.target.value)}
          />
        </Field>
      </div>

      <div className="form-actions">
        <button type="submit" className="btn btn--primary" disabled={submitting}>
          {editing ? (submitting ? 'Saving…' : 'Save changes') : submitting ? 'Adding…' : 'Add quote'}
        </button>
        {onCancel && (
          <button type="button" className="btn btn--secondary" onClick={onCancel} disabled={submitting}>
            Cancel
          </button>
        )}
      </div>
    </form>
  )
}
