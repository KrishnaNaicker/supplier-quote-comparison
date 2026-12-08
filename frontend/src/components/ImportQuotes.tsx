import { type DragEvent, useRef, useState } from 'react'
import { ApiError, api } from '../api/client'
import type { RowErrorDetail } from '../api/types'
import { Alert } from './Alert'

const COLUMNS = [
  { name: 'supplier_name', optional: false },
  { name: 'unit_price', optional: false },
  { name: 'currency', optional: false },
  { name: 'lead_time_days', optional: false },
  { name: 'payment_terms', optional: false },
  { name: 'remarks', optional: true },
]

type Result =
  | { kind: 'success'; imported: number }
  | { kind: 'error'; message: string; rows: RowErrorDetail[] }

interface ImportQuotesProps {
  rfqId: number
  onImported: () => void
}

export function ImportQuotes({ rfqId, onImported }: ImportQuotesProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [result, setResult] = useState<Result | null>(null)

  function choose(next: File | null) {
    setFile(next)
    setResult(null)
  }

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setDragging(false)
    choose(event.dataTransfer.files[0] ?? null)
  }

  async function handleImport() {
    if (!file) return
    setUploading(true)
    setResult(null)
    try {
      const { imported } = await api.importQuotes(rfqId, file)
      setResult({ kind: 'success', imported })
      setFile(null)
      if (inputRef.current) inputRef.current.value = ''
      onImported()
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      setResult({ kind: 'error', message: error.message, rows: error.rowErrors })
    } finally {
      setUploading(false)
    }
  }

  return (
    <section className="card form-card" aria-labelledby="import-title">
      <div className="card-header">
        <h2 className="section-title" id="import-title">
          Import quotes
        </h2>
        <p className="section-subtitle">CSV (UTF-8) or Excel .xlsx, up to 1 MB and 500 rows.</p>
      </div>

      <div>
        <p className="label">Columns (header row)</p>
        <ul className="chips">
          {COLUMNS.map((col) => (
            <li key={col.name} className={col.optional ? 'chip chip--optional' : 'chip'}>
              <span className="mono">{col.name}</span>
              {col.optional && <span className="chip-note">optional</span>}
            </li>
          ))}
        </ul>
        <p className="import-note">All rows must be valid — if any row has an error, nothing is imported.</p>
      </div>

      <label
        className={`dropzone${dragging ? ' is-dragging' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        <input
          ref={inputRef}
          type="file"
          className="visually-hidden"
          accept=".csv,.xlsx"
          onChange={(e) => choose(e.target.files?.[0] ?? null)}
        />
        {file ? (
          <span>
            <span className="dropzone-file">{file.name}</span>
            <span className="muted"> · click to choose another file</span>
          </span>
        ) : (
          <span>
            <span className="dropzone-action">Choose a file</span>
            <span className="muted"> or drag it here</span>
          </span>
        )}
      </label>

      <div className="form-actions">
        <button
          type="button"
          className="btn btn--primary"
          disabled={!file || uploading}
          onClick={handleImport}
        >
          {uploading ? 'Importing…' : 'Import file'}
        </button>
      </div>

      {result?.kind === 'success' && (
        <Alert
          tone="success"
          title={`Imported ${result.imported} ${result.imported === 1 ? 'quote' : 'quotes'}`}
        />
      )}
      {result?.kind === 'error' && (
        <Alert tone="danger" title={result.message}>
          {result.rows.length > 0 && <ImportErrorTable rows={result.rows} />}
        </Alert>
      )}
    </section>
  )
}

function ImportErrorTable({ rows }: { rows: RowErrorDetail[] }) {
  return (
    <div className="table-scroll">
      <table className="table table--errors">
        <thead>
          <tr>
            <th scope="col" className="num">Row</th>
            <th scope="col">Column</th>
            <th scope="col">Problem</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((error, index) => (
            <tr key={index}>
              <td className="num">{error.row}</td>
              <td>{error.column ? <span className="mono">{error.column}</span> : '—'}</td>
              <td>{error.message}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
