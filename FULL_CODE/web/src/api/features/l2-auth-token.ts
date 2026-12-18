/**
 * F18 (L2): the signed-in session token, kept in sessionStorage (this tab only; closing it signs out).
 * No imports, so `api/client.ts` can read it without a cycle.
 */
export interface StoredSession {
  token: string
  name: string
  role: 'nurse' | 'doctor' | 'admin'
  expires_at: string
}

const KEY = 'nexus-auth'
const listeners = new Set<() => void>()
let cached: StoredSession | null | undefined

function read(): StoredSession | null {
  if (cached !== undefined) return cached
  try {
    const raw = typeof sessionStorage === 'undefined' ? null : sessionStorage.getItem(KEY)
    cached = raw ? (JSON.parse(raw) as StoredSession) : null
  } catch {
    cached = null
  }
  return cached
}

export function getSession(): StoredSession | null {
  return read()
}

export function setSession(session: StoredSession | null): void {
  cached = session
  try {
    if (session) sessionStorage.setItem(KEY, JSON.stringify(session))
    else sessionStorage.removeItem(KEY)
  } catch {
    /* private mode: keep it in memory only */
  }
  for (const fn of listeners) fn()
}

export function subscribeSession(fn: () => void): () => void {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

/** `{ Authorization: 'Bearer …' }` while signed in, else `{}`. */
export function authHeader(): Record<string, string> {
  const s = read()
  return s ? { Authorization: `Bearer ${s.token}` } : {}
}
