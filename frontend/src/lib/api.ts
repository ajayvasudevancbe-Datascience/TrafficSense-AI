export class ApiError extends Error {
  code: string
  status: number
  constructor(message: string, code = 'error', status = 0) {
    super(message)
    this.code = code
    this.status = status
  }
}

type Opts = RequestInit & { json?: unknown }

async function request<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const { json, ...rest } = opts
  const init: RequestInit = { ...rest, headers: { ...(rest.headers || {}) } }
  if (json !== undefined) {
    init.body = JSON.stringify(json)
    ;(init.headers as Record<string, string>)['Content-Type'] = 'application/json'
  }
  let res: Response
  try {
    res = await fetch(path, init)
  } catch (e) {
    throw new ApiError('Could not reach the backend at ' + window.location.origin + '. Is uvicorn running?', 'network', 0)
  }
  if (!res.ok) {
    let code = 'error'
    let message = `Request failed (${res.status})`
    try {
      const data = await res.json()
      const d = data?.detail
      if (typeof d === 'string') message = d
      else if (Array.isArray(d)) {
        code = 'validation_error'
        message = d.map((item: any) => {
          const field = Array.isArray(item?.loc) ? item.loc.slice(1).join('.') : ''
          return `${field ? `${field}: ` : ''}${item?.msg || 'Invalid request value'}`
        }).join('; ') || message
      }
      else if (d && typeof d === 'object') {
        code = d.code || code
        message = d.message || message
      }
    } catch {
      /* not JSON */
    }
    throw new ApiError(message, code, res.status)
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export const api = {
  get: <T = any>(path: string) => request<T>(path),
  post: <T = any>(path: string, json?: unknown) => request<T>(path, { method: 'POST', json }),
  put: <T = any>(path: string, json?: unknown) => request<T>(path, { method: 'PUT', json }),
  patch: <T = any>(path: string, json?: unknown) => request<T>(path, { method: 'PATCH', json }),
  del: <T = any>(path: string) => request<T>(path, { method: 'DELETE' }),
  upload: async <T = any>(path: string, file: File): Promise<T> => {
    const fd = new FormData()
    fd.append('file', file)
    const res = await fetch(path, { method: 'POST', body: fd })
    if (!res.ok) {
      let code = 'error'
      let message = `Upload failed (${res.status})`
      try {
        const data = await res.json()
        if (data?.detail?.message) {
          message = data.detail.message
          code = data.detail.code || code
        }
      } catch {}
      throw new ApiError(message, code, res.status)
    }
    return res.json()
  },
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.message
  if (e instanceof Error) return e.message
  return String(e)
}

export function fmt(v: unknown, digits = 2): string {
  if (v === null || v === undefined || v === '') return '—'
  const n = typeof v === 'number' ? v : Number(v)
  if (Number.isNaN(n)) return String(v)
  return n.toLocaleString('en-US', { maximumFractionDigits: digits })
}

export function pct(v: unknown): string {
  if (v === null || v === undefined) return '—'
  return `${fmt(v, 1)}%`
}
