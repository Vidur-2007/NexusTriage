/** MSW handlers for F37 / F38. Made-up rows in the servers' shapes; not pack data. */
import { http, HttpResponse } from 'msw'
import type { DataQuality } from '@/api/features/l3-dataquality'
import type { Incident, IncidentInput, IncidentList, SafetyBoard } from '@/api/features/l3-safetyboard'

export const mockDataQuality = (): DataQuality => ({
  visits: 30327,
  fields: [
    { field: 'bp_systolic', missing: 0.2238, implausible: 0, recovered: 0.0138, n: 30327 },
    { field: 'temp_c', missing: 0.1086, implausible: 0, recovered: 0.0445, n: 30327 },
    { field: 'spo2_pct', missing: 0.1192, implausible: 0.0122, recovered: 0, n: 30327 },
  ],
  bp_zero: 374, bp_zero_share: 0.0123, junk: 993, junk_share: 0.0327,
  languages: { hinglish: 0.56, en: 0.26, 'hi-deva': 0.05 },
  by_day: [{ date: '2026-08-03', visits: 1124, any_missing: 0.44, implausible: 11, recovered: 66, bp_zero: 16, junk: 37 }],
  fixes: [
    { kind: 'temp_fahrenheit', count: 1270, examples: [{ visit_id: 'OPD-MOCK0001', field: 'temp_c', raw: '102', used: '38.9', note: '102 read as °F → 38.9 °C' }] },
    { kind: 'spo2_implausible', count: 369, examples: [{ visit_id: 'OPD-MOCK0002', field: 'spo2_pct', raw: '110', used: 'not used', note: '110 % outside 50–100: re-measure' }] },
  ],
  source: 'mock',
})

export const mockBoard = (filled = true): SafetyBoard => ({
  date: '2026-08-25', now: '2026-08-25T11:00:00',
  sections: [
    filled
      ? { key: 'alerts', source: 'alerts', available: true, reason: '', simulated: true, rules: [], metrics: [{ key: 'raised', value: 2, unit: '' }, { key: 'median_ack', value: 2, unit: 'min' }] }
      : { key: 'alerts', source: 'alerts', available: false, reason: 'no alerts recorded for this day', simulated: false, rules: [], metrics: [] },
    { key: 'first_assessment', source: 'queue, tokens, actions', available: filled, reason: '', simulated: false, rules: [], metrics: filled ? [{ key: 'within_target', value: 0.5, unit: 'share' }] : [] },
    { key: 'unattended', source: 'queue, actions', available: filled, reason: '', simulated: false, rules: [], metrics: filled ? [{ key: 'unattended', value: 1, unit: '' }] : [] },
    { key: 'recheck', source: 'L2 re-check reminders', available: false, reason: 'not installed', simulated: false, rules: [], metrics: [] },
    { key: 'rule_hits', source: 'triage_history vs holdout run', available: filled, reason: '', simulated: false, metrics: [], rules: filled ? [{ rule_id: 'B.RED_FLAG', day: 1, day_per_100: 50, holdout_per_100: 3.3 }] : [] },
  ],
})

let items: Incident[] = []
export const mockIncidents = (): IncidentList => ({
  items: [...items].reverse(),
  trend: items.length ? [{ date: items[0]!.created_at.slice(0, 10), total: items.length, by_severity: { low: items.length } }] : [],
  by_type: {}, by_status: {},
  types: ['near_miss', 'wrong_level', 'delay', 'equipment', 'communication', 'other'],
  severities: ['none', 'low', 'moderate', 'severe'],
  statuses: ['open', 'reviewing', 'closed'],
})

export const handlers = [
  http.get('*/api/dataquality', () => HttpResponse.json(mockDataQuality())),
  http.get('*/api/safetyboard', () => HttpResponse.json(mockBoard())),
  http.get('*/api/incidents', () => HttpResponse.json(mockIncidents())),
  http.post('*/api/incidents', async ({ request }) => {
    const b = (await request.json()) as IncidentInput
    const inc: Incident = { id: items.length + 1, created_at: new Date().toISOString(), type: b.type, severity: b.severity, description: b.description, visit_id: b.visit_id, reporter: b.anonymous ? 'anonymous' : b.role, status: 'open', review_note: '', reviewed_by: '', reviewed_at: null }
    items = [...items, inc]
    return HttpResponse.json(inc)
  }),
  http.post('*/api/incidents/:id/review', async ({ params, request }) => {
    const { status } = (await request.json()) as { status: string }
    items = items.map((i) => (i.id === Number(params.id) ? { ...i, status } : i))
    return HttpResponse.json(items.find((i) => i.id === Number(params.id)))
  }),
]
