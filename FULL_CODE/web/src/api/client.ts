/**
 * Fetch wrapper. Mocks are on by default (MSW, same-origin). `vite --mode real` (npm run dev:real) or
 * VITE_USE_MOCKS=false talks to the FastAPI backend through the dev/preview server's /api proxy
 * (target VITE_API_URL, default http://localhost:8000), so calls are same-origin. VITE_API_BASE, if set,
 * makes the browser call that origin directly instead (a static host with no proxy; needs backend CORS).
 * When signed in (L2 F18), every request carries `Authorization: Bearer <token>`.
 */
import { authHeader } from './features/l2-auth-token'

export const USE_MOCKS = import.meta.env.MODE !== 'real' && import.meta.env.VITE_USE_MOCKS !== 'false'
export const API_URL: string = USE_MOCKS ? '' : (import.meta.env.VITE_API_BASE ?? '')

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown
  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : `HTTP ${status}`)
    this.status = status
    this.detail = detail
  }
}

export function apiUrl(path: string): string {
  return `${API_URL}/api${path}`
}

export function wsUrl(path: string): string {
  const base = API_URL || window.location.origin
  return `${base.replace(/^http/, 'ws')}/api${path}`
}

async function parse(res: Response): Promise<unknown> {
  const type = res.headers.get('content-type') ?? ''
  if (type.includes('application/json')) return res.json()
  return res.text()
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isForm = init.body instanceof FormData
  const res = await fetch(apiUrl(path), {
    ...init,
    headers: isForm ? { ...authHeader(), ...init.headers } : { 'Content-Type': 'application/json', ...authHeader(), ...init.headers },
  })
  const body = await parse(res)
  if (!res.ok) {
    const detail = typeof body === 'object' && body && 'detail' in body ? (body as { detail: unknown }).detail : body
    throw new ApiError(res.status, detail)
  }
  return body as T
}

export const get = <T>(path: string) => request<T>(path)
export const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: 'POST', body: body instanceof FormData ? body : JSON.stringify(body ?? {}) })
