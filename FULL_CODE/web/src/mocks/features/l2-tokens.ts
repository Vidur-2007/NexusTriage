/** MSW handlers for F6 (L2): tokens, call next and seen through the core mock queue, and the display. */
import { delay, http, HttpResponse } from 'msw'
import type { CallNextResponse, DisplayPayload, MissResult, NowCalling, TokensResponse } from '@/api/features/l2-tokens'
import type { QueueItem } from '@/api/types'
import { calls, closeConsult, consults, MOCK_MIN_PER_PATIENT, mockQueue, tokenOf } from './l2-queue'

const api = (path: string) => `*/api${path}`
const ROOMS = ['Room 1', 'Room 2']
/** F31 mock: visits marked not present (token), and how often. */
const missed = new Map<string, { token: number; count: number; at: number }>()
const MAX_MISSED = 3
/** Mock recall: a missed patient is skipped for a minute (the real server: recall_after_min, queue clock). */
const MOCK_RECALL_MS = 60_000

async function act(url: string, visitId: string, action: 'call' | 'seen', role: string, reason = ''): Promise<QueueItem> {
  const res = await fetch(new URL(`/api/queue/${encodeURIComponent(visitId)}/action`, url), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, role, reason }),
  })
  return (await res.json()) as QueueItem
}

export const handlers = [
  http.post(api('/tokens/:visitId/not-present'), async ({ params, request }) => {
    const visitId = String(params.visitId)
    const call = calls.get(visitId)
    if (!call) return HttpResponse.json({ detail: 'not called to a room' }, { status: 409 })
    calls.delete(visitId)
    closeConsult(visitId)
    const count = (missed.get(visitId)?.count ?? 0) + 1
    const left = count >= MAX_MISSED
    if (left) {
      missed.delete(visitId)
      await act(request.url, visitId, 'seen', 'nurse', 'left without being seen')
    } else missed.set(visitId, { token: call.token, count, at: Date.now() })
    const res: MissResult = { visit_id: visitId, token: call.token, missed_count: count, max_missed: MAX_MISSED, left, recall_after_min: 10 }
    return HttpResponse.json(res)
  }),
  http.post(api('/tokens/:visitId/move'), async ({ params, request }) => {
    const visitId = String(params.visitId)
    const { room = '' } = (await request.json()) as { room?: string }
    const call = calls.get(visitId)
    if (!call) return HttpResponse.json({ detail: 'not called to a room' }, { status: 409 })
    if (!ROOMS.includes(room) || room === call.room) return HttpResponse.json({ detail: 'unknown or same room' }, { status: 422 })
    calls.set(visitId, { ...call, room })
    for (const c of consults) if (c.visit_id === visitId && c.seen_wall === null) c.room = room
    return HttpResponse.json({ visit_id: visitId, token: call.token, room, called_at: call.called_at })
  }),
  http.get(api('/tokens'), async ({ request }) => {
    const queue = await mockQueue(request.url)
    const body: TokensResponse = {
      rooms: ROOMS,
      tokens: queue.map((i) => ({ visit_id: i.visit_id, token: tokenOf(i.visit_id), room: calls.get(i.visit_id)?.room ?? '', called_at: calls.get(i.visit_id)?.called_at ?? null })),
      loads: ROOMS.map((room) => ({ room, busy: consults.some((c) => c.room === room && c.seen_wall === null), idle_since: null, consults_last_hour: consults.filter((c) => c.room === room).length })),
      suggested_room: null,
    }
    const free = body.loads.filter((l) => !l.busy)
    body.suggested_room = [...(free.length ? free : body.loads)].sort((a, b) => a.consults_last_hour - b.consults_last_hour)[0]?.room ?? null
    return HttpResponse.json(body)
  }),
  http.post(api('/tokens/call-next'), async ({ request }) => {
    const body = (await request.json()) as { room?: string; role?: string }
    const room = body.room ?? ''
    if (!ROOMS.includes(room)) return HttpResponse.json({ detail: `unknown room ${room}` }, { status: 422 })
    const next = (await mockQueue(request.url)).find((i) => i.status !== 'called' && i.status !== 'seen' && !(Date.now() - (missed.get(i.visit_id)?.at ?? 0) < MOCK_RECALL_MS))
    if (!next) return HttpResponse.json({ detail: 'nobody is waiting' }, { status: 404 })
    const item = await act(request.url, next.visit_id, 'call', body.role ?? 'nurse', room)
    const token = tokenOf(next.visit_id)
    const now = new Date().toISOString()
    const prior = missed.get(next.visit_id)
    if (prior) missed.set(next.visit_id, { ...prior, at: 0 })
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
      missed: [...missed.entries()].filter(([vid]) => !calls.has(vid)).map(([, m]) => m.token).reverse().slice(0, 5),
      rotate_languages_s: 8,
      announce: true,
      updated_at: new Date().toISOString(),
    }
    return (await delay(40), HttpResponse.json(body))
  }),
]
