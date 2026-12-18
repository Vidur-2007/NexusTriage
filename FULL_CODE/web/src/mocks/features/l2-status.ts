/** MSW handlers for F30 (L2): the patient status page built from the mock queue and mock calls. */
import { http, HttpResponse } from 'msw'
import type { PatientStatus } from '@/api/features/l2-status'
import { calls, MOCK_MIN_PER_PATIENT, mockQueue, tokenOf } from './l2-queue'

const api = (path: string) => `*/api${path}`
const given = new Set<number>()

export const handlers = [
  http.get(api('/status/feedback/summary'), () =>
    HttpResponse.json({ n: given.size, questions: {}, complaints: 0, with_comment: 0, by_date: {} }),
  ),
  http.get(api('/status/:token'), async ({ params, request }) => {
    const token = Number(params.token)
    const queue = await mockQueue(request.url)
    const item = queue.find((i) => tokenOf(i.visit_id) === token)
    if (!item) return HttpResponse.json({ detail: `no token ${token} today` }, { status: 404 })
    const call = calls.get(item.visit_id)
    const waiting = queue.filter((i) => !calls.has(i.visit_id))
    const ahead = waiting.findIndex((i) => i.visit_id === item.visit_id)
    const p50 = Math.max(0, ahead) * MOCK_MIN_PER_PATIENT
    const latest = new Map([...calls.values()].map((c) => [c.room, c]))
    const body: PatientStatus = {
      token, date: new Date().toISOString().slice(0, 10), state: call ? 'called' : 'waiting',
      people_ahead: call ? null : ahead, wait: call ? null : { p10: p50 * 0.6, p50, p90: p50 * 1.6 + 1 },
      room: call?.room ?? '', missed_count: 0,
      now_calling: [...latest.values()].map(({ token: t, room, called_at }) => ({ token: t, room, called_at })),
      department: item.status === 'accepted' ? item.department : null, directions: null,
      feedback_open: false, delay_reasons: [], poll_s: 10, updated_at: new Date().toISOString(),
    }
    return HttpResponse.json(body)
  }),
  http.post(api('/status/:token/feedback'), ({ params }) => {
    given.add(Number(params.token))
    return HttpResponse.json({ id: given.size, created_at: new Date().toISOString() })
  }),
]
