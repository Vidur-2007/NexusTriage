/** MSW handlers for F4/F5 (L2): GET /api/waits, /api/waits/:id, /api/reassess, /api/reassess/compliance. */
import { delay, http, HttpResponse } from 'msw'
import type { DelayReason, LiveAccuracy, DueRecheck, ReassessResponse, WaitEstimate, WaitsResponse } from '@/api/features/l2-waits'
import { MOCK_MIN_PER_PATIENT, mockQueue } from './l2-queue'

const api = (path: string) => `*/api${path}`
const ASSUMES = 'Assumes no new emergencies arrive; Level 3–5 waits grow if they do.'
const TARGET: Record<string, number | null> = { '1': null, ABSTAIN: 5, '2': 15, '3': 60, '4': 120, '5': 180 }
const REPEAT: Record<string, number> = { ABSTAIN: 5, '2': 10, '3': 30, '4': 60, '5': 180 }

async function estimates(url: string): Promise<WaitEstimate[]> {
  const waiting = (await mockQueue(url)).filter((i) => i.status !== 'called' && i.status !== 'seen')
  const ahead: Record<string, number> = {}
  return waiting.map((item, i) => {
    const p50 = Math.max(0, (i - 1) * MOCK_MIN_PER_PATIENT)
    const est = { visit_id: item.visit_id, position: i + 1, ahead: { ...ahead }, minutes_p10: +(p50 * 0.8).toFixed(1), minutes_p50: +p50.toFixed(1), minutes_p90: +(p50 * 1.25 + 0.5).toFixed(1), assumes: ASSUMES }
    ahead[String(item.level)] = (ahead[String(item.level)] ?? 0) + 1
    return est
  })
}

export const handlers = [
  http.get(api('/waits'), async ({ request }) => {
    const est = await estimates(request.url)
    const body: WaitsResponse = {
      queue_time: new Date().toISOString(),
      enabled: true,
      average_p50_min: est.length ? +(est.reduce((a, e) => a + e.minutes_p50, 0) / est.length).toFixed(1) : null,
      estimates: est,
      assumes: ASSUMES,
      backtest: {
        label: 'simulated day',
        dates: ['2026-08-25', '2026-08-27'],
        mae_by_level: { '1': 0.24, ABSTAIN: 0.21, '2': 0.21, '3': 0.22, '4': 1.39, '5': 70.15, all: 22.43 },
        coverage_by_level: { '1': 0.75, ABSTAIN: 0.826, '2': 0.816, '3': 0.848, '4': 0.498, '5': 0.075, all: 0.447 },
      },
      model: { version: 'v2', reason: 'v2 beat v1 on the holdout days (MAE 5.67 vs 23.9 min)', v1_mae: 23.9, v2_mae: 5.67 },
    }
    return (await delay(40), HttpResponse.json(body))
  }),
  http.get(api('/waits/accuracy'), () => {
    const body: LiveAccuracy = { n: 0, open: 0, by_level: {}, versions: {} }
    return HttpResponse.json(body)
  }),
  http.get(api('/waits/:visitId/reasons'), async ({ params, request }) => {
    const queue = await mockQueue(request.url)
    const me = queue.findIndex((i) => i.visit_id === params.visitId)
    const own = queue[me]
    const urgent = (l: unknown) => l === 1 || l === 2 || l === 'ABSTAIN'
    const n = own && !urgent(own.level) ? queue.slice(0, me).filter((i) => urgent(i.level) && i.arrival_ts > own.arrival_ts).length : 0
    const body: DelayReason[] = n ? [{ code: 'emergencies_ahead', n, usual: null, weekday: null, hour: null, room: '', simulated: false }] : []
    return HttpResponse.json(body)
  }),
  http.get(api('/waits/:visitId'), async ({ params, request }) => {
    const est = (await estimates(request.url)).find((e) => e.visit_id === params.visitId)
    return est ? HttpResponse.json(est) : HttpResponse.json({ detail: 'not waiting' }, { status: 404 })
  }),
  http.get(api('/reassess'), async ({ request }) => {
    const due: DueRecheck[] = (await mockQueue(request.url))
      .filter((i) => i.status !== 'called' && i.status !== 'seen')
      .flatMap((i) => {
        const level = String(i.level)
        const target = TARGET[level]
        if (target == null || i.waited_min < target) return []
        return [{
          visit_id: i.visit_id, level, waited_min: i.waited_min, due_since_min: +(i.waited_min - target).toFixed(1),
          kind: level === '5' ? 'courtesy' : 'first', interval_min: target,
          reason: `Waited ${Math.round(i.waited_min)} min, Level ${level} target is ${target} min (primer Section 2)`,
          unattended: i.status === 'waiting' && i.waited_min > 2 * target,
        } satisfies DueRecheck]
      })
      .sort((a, b) => b.due_since_min - a.due_since_min)
    const body: ReassessResponse = { queue_time: new Date().toISOString(), due, unattended: due.filter((d) => d.unattended).length }
    return HttpResponse.json(body)
  }),
  http.get(api('/reassess/compliance'), ({ request }) => {
    const date = new URL(request.url).searchParams.get('date') ?? new Date().toISOString().slice(0, 10)
    return HttpResponse.json({ date, due: 12, done_in_time: 9, share: 0.75, by_level: { '3': { due: 8, done_in_time: 6 }, '4': { due: 4, done_in_time: 3 } }, repeat: REPEAT })
  }),
]
