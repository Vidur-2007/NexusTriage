/** MSW handlers for F6 (L2): tokens, call next and seen through the core mock queue, and the display. */
import { delay, http, HttpResponse } from 'msw'
import type { CallNextResponse, DisplayPayload, NowCalling, TokensResponse } from '@/api/features/l2-tokens'
import type { QueueItem } from '@/api/types'
import { calls, closeConsult, consults, MOCK_MIN_PER_PATIENT, mockQueue, tokenOf } from './l2-queue'

const api = (path: string) => `*/api${path}`
const ROOMS = ['Room 1', 'Room 2']

async function act(url: string, visitId: string, action: 'call' | 'seen', role: string, reason = ''): Promise<QueueItem> {
  const res = await fetch(new URL(`/api/queue/${encodeURIComponent(visitId)}/action`, url), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, role, reason }),
  })
  return (await res.json()) as QueueItem
}

export const handlers = [
  http.get(api('/tokens'), async ({ request }) => {
    const queue = await mockQueue(request.url)
    const body: TokensResponse = {
      rooms: ROOMS,
      tokens: queue.map((i) => ({ visit_id: i.visit_id, token: tokenOf(i.visit_id), room: calls.get(i.visit_id)?.room ?? '', called_at: calls.get(i.visit_id)?.called_at ?? null })),
    }
    return HttpResponse.json(body)
  }),
  http.post(api('/tokens/call-next'), async ({ request }) => {
    const body = (await request.json()) as { room?: string; role?: string }
    const room = body.room ?? ''
    if (!ROOMS.includes(room)) return HttpResponse.json({ detail: `unknown room ${room}` }, { status: 422 })
    const next = (await mockQueue(request.url)).find((i) => i.status !== 'called' && i.status !== 'seen')
    if (!next) return HttpResponse.json({ detail: 'nobody is waiting' }, { status: 404 })
    const item = await act(request.url, next.visit_id, 'call', body.role ?? 'nurse', room)
    const token = tokenOf(next.visit_id)
    const now = new Date().toISOString()
    calls.set(next.visit_id, { visit_id: next.visit_id, token, room, called_at: now })
    consults.push({ visit_id: next.visit_id, room, token, called_wall: now, seen_wall: null, minutes: null })
    const res: CallNextResponse = { item, token, room }
    return (await delay(40), HttpResponse.json(res))
  }),
  http.post(api('/tokens/:visitId/seen'), async ({ params, request }) => {
    const body = (await request.json().catch(() => ({}))) as { role?: string }
    const visitId = String(params.visitId)
    closeConsult(visitId)
    return HttpResponse.json(await act(request.url, visitId, 'seen', body.role ?? 'doctor'))
  }),
  http.get(api('/display'), async ({ request }) => {
    const waiting = (await mockQueue(request.url)).filter((i) => i.status !== 'called' && i.status !== 'seen')
    const latest = new Map<string, NowCalling>()
    for (const c of [...calls.values()].sort((a, b) => a.called_at.localeCompare(b.called_at))) latest.set(c.room, { token: c.token, room: c.room, called_at: c.called_at })
    const body: DisplayPayload = {
      now_calling: [...latest.values()].sort((a, b) => b.called_at.localeCompare(a.called_at)),
      next_tokens: waiting.slice(0, 10).map((i) => tokenOf(i.visit_id)),
      waiting: waiting.length,
      typical_wait_min: waiting.length ? Math.round((waiting.length / 2) * MOCK_MIN_PER_PATIENT) : null,
      rotate_languages_s: 8,
      announce: true,
      updated_at: new Date().toISOString(),
    }
    return (await delay(40), HttpResponse.json(body))
  }),
]
