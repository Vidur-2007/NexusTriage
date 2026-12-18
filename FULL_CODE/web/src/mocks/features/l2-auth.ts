/** MSW handlers for F18 (L2): sign-in is off in mock mode (the role switch is used), as on a default server. */
import { http, HttpResponse } from 'msw'
import type { MeResponse } from '@/api/features/l2-auth'

const api = (path: string) => `*/api${path}`
const me: MeResponse = { enabled: false, signed_in: false, name: '', role: null, expires_at: null, idle_timeout_min: 15, warn_before_min: 2 }

export const handlers = [
  http.get(api('/auth/me'), () => HttpResponse.json(me)),
  http.post(api('/auth/ping'), () => HttpResponse.json(me)),
  http.post(api('/auth/login'), () => HttpResponse.json({ detail: 'sign-in is off (mock API)' }, { status: 409 })),
  http.post(api('/auth/logout'), () => HttpResponse.json({ signed_out: false })),
]
