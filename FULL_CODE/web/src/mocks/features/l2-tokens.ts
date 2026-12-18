/** MSW handlers for F6 (L2): GET /api/display, POST /api/tokens/call-next, POST /api/tokens/{id}/seen. */
import { delay, http, HttpResponse } from 'msw'
import type { CallNextResponse, DisplayPayload, NowCalling } from '@/api/features/l2-tokens'
import { queueItem } from '../fixtures/generate'

const api = (path: string) => `*/api${path}`
const ROOMS = ['Room 1', 'Room 2']

// A small, self-contained waiting room: tokens 1..40 waiting, two already called.
const state = {
  waiting: Array.from({ length: 38 }, (_, i) => i + 3),
  calls: [
    { token: 1, room: 'Room 1', called_at: new Date(Date.now() - 4 * 60_000).toISOString() },
    { token: 2, room: 'Room 2', called_at: new Date(Date.now() - 2 * 60_000).toISOString() },
  ] as NowCalling[],
}

function payload(): DisplayPayload {
  const latest = new Map<string, NowCalling>()
  for (const c of state.calls) latest.set(c.room, c)
  return {
    now_calling: [...latest.values()].sort((a, b) => b.called_at.localeCompare(a.called_at)),
    next_tokens: state.waiting.slice(0, 10),
    waiting: state.waiting.length,
    typical_wait_min: Math.max(1, Math.round(state.waiting.length * 0.42)),
    rotate_languages_s: 8,
    announce: true,
    updated_at: new Date().toISOString(),
  }
}

function call(room: string): CallNextResponse | null {
  const token = state.waiting.shift()
  if (token === undefined) return null
  const c = { token, room, called_at: new Date().toISOString() }
  state.calls.push(c)
  const item = { ...queueItem(`OPD-T${String(token).padStart(6, '0')}`, 4, 30, new Date()), status: 'called' }
  return { item, token, room }
}

export const handlers = [
  http.get(api('/display'), async () => (await delay(40), HttpResponse.json(payload()))),
  http.post(api('/tokens/call-next'), async ({ request }) => {
    const body = (await request.json()) as { room?: string }
    const res = call(body.room && ROOMS.includes(body.room) ? body.room : 'Room 1')
    return res ? HttpResponse.json(res) : HttpResponse.json({ detail: 'nobody is waiting' }, { status: 404 })
  }),
  http.post(api('/tokens/:visitId/seen'), async ({ params }) =>
    HttpResponse.json({ ...queueItem(String(params.visitId), 4, 30, new Date()), status: 'seen' }),
  ),
]
