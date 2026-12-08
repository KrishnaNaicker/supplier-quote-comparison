import { type FormEvent, useState } from 'react'
import { ApiError, api } from '../api/client'
import type { CurrencyCode } from '../api/types'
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
  onAdded: () => void
}

export function QuoteForm({ rfqId, currencies, defaultCurrency, onAdded }: QuoteFormProps) {
  const empty: Values = {
    supplier_name: '',
    unit_price: '',
    currency: defaultCurrency,
    lead_time_days: '',
    payment_terms: '',
    remarks: '',
  }
  const [values, setValues] = useState<Values>(empty)
  const [errors, setErrors] = useState<Errors>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [added, setAdded] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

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
    try {
      const quote = await api.createQuote(rfqId, {
        supplier_name: values.supplier_name.trim(),
        unit_price: values.unit_price.trim(), // stays a string: no float rounding
        currency: values.currency,
        lead_time_days: Number(values.lead_time_days),
        payment_terms: values.payment_terms.trim(),
        remarks: values.remarks.trim() || null,
      })
      // Clear the form but keep the chosen currency for the next quote.
      setValues({ ...empty, currency: values.currency })
      setErrors({})
      setAdded(`Added quote from ${quote.supplier_name}.`)
      onAdded()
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
        <h2 className="section-title">Add quote</h2>
        <p className="section-subtitle">Enter the supplier's unit price; the total is calculated for you.</p>
      </div>
      {formError && <Alert tone="danger" title={formError} />}
      {added && <Alert tone="success" title={added} />}

      <div className="form-grid">
        <Field label="Supplier" htmlFor="quote-supplier_name" error={errors.supplier_name} className="span-2">
          <input
            className="input"
            {...fieldA11y('quote-supplier_name', errors.supplier_name)}
            value={values.supplier_name}
            maxLength={200}
            onChange={(e) => update('supplier_name', e.target.value)}
          />
        </Field>
        <Field label="Unit price" htmlFor="quote-unit_price" error={errors.unit_price}>
          <input
            className="input input--numeric"
            {...fieldA11y('quote-unit_price', errors.unit_price)}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0.00"
            value={values.unit_price}
            onChange={(e) => update('unit_price', e.target.value)}
          />
        </Field>
        <Field label="Currency" htmlFor="quote-currency" error={errors.currency}>
          <select
            className="input mono"
            {...fieldA11y('quote-currency', errors.currency)}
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
        <Field label="Lead time (days)" htmlFor="quote-lead_time_days" error={errors.lead_time_days}>
          <input
            className="input input--numeric"
            {...fieldA11y('quote-lead_time_days', errors.lead_time_days)}
            type="number"
            inputMode="numeric"
            min={0}
            step={1}
            value={values.lead_time_days}
            onChange={(e) => update('lead_time_days', e.target.value)}
          />
        </Field>
        <Field label="Payment terms" htmlFor="quote-payment_terms" error={errors.payment_terms} className="span-3">
          <input
            className="input"
            {...fieldA11y('quote-payment_terms', errors.payment_terms)}
            maxLength={200}
            placeholder="e.g. Net 30"
            value={values.payment_terms}
            onChange={(e) => update('payment_terms', e.target.value)}
          />
        </Field>
        <Field label="Remarks" htmlFor="quote-remarks" error={errors.remarks} optional className="span-full">
          <textarea
            className="input textarea"
            {...fieldA11y('quote-remarks', errors.remarks)}
            rows={2}
            value={values.remarks}
            onChange={(e) => update('remarks', e.target.value)}
          />
        </Field>
      </div>

      <div className="form-actions">
        <button type="submit" className="btn btn--primary" disabled={submitting}>
          {submitting ? 'Adding…' : 'Add quote'}
        </button>
      </div>
    </form>
  )
}
