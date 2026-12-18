/**
 * F3 on the mock API: the board is the mock queue's Level 1/2 and nurse-now items; a timeline has only
 * "arrived" and "triaged". There is no data pack in the browser, so there is never an FCFS comparison
 * (the real API reads it from arrival_log.csv and the simulator). Owner: L1.
 */
import { http, HttpResponse } from 'msw'
import type { BoardCase, CaseTimeline, EmergencyBoard } from '@/api/features/l1-emergency'
import type { QueueItem } from '@/api/types'

const api = (path: string) => `*/api${path}`
const ON_BOARD = new Set(['1', '2', 'ABSTAIN'])

const queue = async () => (await (await fetch('/api/queue')).json()) as QueueItem[]

export const handlers = [
  http.get(api('/emergency/cases'), async () => {
    const now = new Date()
    const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 19)
    const cases: BoardCase[] = (await queue())
      .filter((i) => ON_BOARD.has(String(i.level)) || ON_BOARD.has(String(i.triaged_level)))
      .map((i) => ({
        visit_id: i.visit_id, level: String(i.level), triaged_level: String(i.triaged_level), department: i.department,
        red_flags: i.red_flags, arrival_ts: i.arrival_ts, status: i.status, waited_min: i.waited_min, called_at: null,
        seen_at: null, alert_status: 'open', alert_simulated: false,
      }))
    return HttpResponse.json({ date: local.slice(0, 10), now: local, levels: ['1', '2', 'ABSTAIN'], cases } satisfies EmergencyBoard)
  }),
  http.get(api('/emergency/:visitId/timeline'), async ({ params }) => {
    const item = (await queue()).find((i) => i.visit_id === String(params.visitId))
    if (!item) return HttpResponse.json({ detail: `${String(params.visitId)} was never queued here` }, { status: 404 })
    const tl: CaseTimeline = {
      visit_id: item.visit_id, arrival_ts: item.arrival_ts, level: String(item.level), triaged_level: String(item.triaged_level),
      department: item.department, status: item.status,
      events: [
        { ts: item.arrival_ts, kind: 'arrived', label: 'Arrived', minutes_from_arrival: 0, simulated: false, actor: '' },
        { ts: item.arrival_ts, kind: 'triaged', label: `Triaged: Level ${String(item.triaged_level)}`, minutes_from_arrival: 0, simulated: false, actor: 'console' },
      ],
      comparison: null,
      comparison_note: 'mock API: no data pack in the browser, so no first-come-first-served time',
    }
    return HttpResponse.json(tl)
  }),
]
