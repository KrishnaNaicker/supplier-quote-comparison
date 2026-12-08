import type {
  ApiErrorBody,
  Comparison,
  CurrencyCode,
  ImportResult,
  Quote,
  QuoteCreate,
  RFQ,
  RFQCreate,
  RowErrorDetail,
} from './types'

/** Thrown for any failed request. Carries the backend's {message, errors}. */
export class ApiError extends Error {
  readonly status: number
  readonly errors: ApiErrorBody['errors']

  constructor(status: number, body: ApiErrorBody) {
    super(body.message)
    this.name = 'ApiError'
    this.status = status
    this.errors = body.errors
  }

  /** Field -> message, for highlighting form inputs (first message per field wins). */
  get fieldErrors(): Record<string, string> {
    const result: Record<string, string> = {}
    for (const error of this.errors) {
      if ('field' in error && !(error.field in result)) result[error.field] = error.message
    }
    return result
  }

  get rowErrors(): RowErrorDetail[] {
    return this.errors.filter((e): e is RowErrorDetail => 'row' in e)
  }
}

function isApiErrorBody(value: unknown): value is ApiErrorBody {
  return (
    typeof value === 'object' &&
    value !== null &&
    typeof (value as ApiErrorBody).message === 'string' &&
    Array.isArray((value as ApiErrorBody).errors)
  )
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...init.headers },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, {
      message: 'Could not reach the server. Check that the backend is running and try again.',
      errors: [],
    })
  }

  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(
      response.status,
      isApiErrorBody(body)
        ? body
        : {
            // Not our API's JSON, e.g. the dev proxy's 502 when the backend is down.
            message:
              response.status >= 500
                ? `The server isn't responding (${response.status}). Check that the backend is running and try again.`
                : `Request failed (${response.status} ${response.statusText})`,
            errors: [],
          },
    )
  }
  return body as T
}

function sendJson<T>(method: 'POST' | 'PUT', path: string, payload: unknown): Promise<T> {
  return request<T>(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

/** DELETE endpoints answer 204 No Content. */
function del(path: string): Promise<void> {
  return request<void>(path, { method: 'DELETE' })
}

export const api = {
  listRfqs: (signal?: AbortSignal) => request<RFQ[]>('/rfqs', { signal }),

  getRfq: (id: number | string, signal?: AbortSignal) =>
    request<RFQ>(`/rfqs/${encodeURIComponent(id)}`, { signal }),

  createRfq: (payload: RFQCreate) => sendJson<RFQ>('POST', '/rfqs', payload),

  /** Full replacement. An unchanged delivery date may already be in the past. */
  updateRfq: (id: number, payload: RFQCreate) => sendJson<RFQ>('PUT', `/rfqs/${id}`, payload),

  /** Also deletes the RFQ's quotes. */
  deleteRfq: (id: number) => del(`/rfqs/${id}`),

  getComparison: (id: number | string, currency: CurrencyCode, signal?: AbortSignal) =>
    request<Comparison>(
      `/rfqs/${encodeURIComponent(id)}/comparison?currency=${encodeURIComponent(currency)}`,
      { signal },
    ),

  createQuote: (rfqId: number, payload: QuoteCreate) =>
    sendJson<Quote>('POST', `/rfqs/${rfqId}/quotes`, payload),

  updateQuote: (rfqId: number, quoteId: number, payload: QuoteCreate) =>
    sendJson<Quote>('PUT', `/rfqs/${rfqId}/quotes/${quoteId}`, payload),

  deleteQuote: (rfqId: number, quoteId: number) => del(`/rfqs/${rfqId}/quotes/${quoteId}`),

  importQuotes: (rfqId: number, file: File) => {
    const form = new FormData()
    form.append('file', file)
    // No Content-Type header: the browser sets the multipart boundary.
    return request<ImportResult>(`/rfqs/${rfqId}/quotes/import`, { method: 'POST', body: form })
  },

  listCurrencies: (signal?: AbortSignal) => request<CurrencyCode[]>('/currencies', { signal }),
}
