/** MSW handlers for F45 / F51. Made-up numbers in the servers' shapes; the audit filter reads the core mock's log. */
import { http, HttpResponse } from 'msw'
import type { AuditEntry, AuditResponse } from '@/api/types'
import type { AuditFiltered, Flow, MeasuredTimes, Summaries, VisitSearch } from '@/api/features/l3-opsextra'

export const mockFlow = (date = '2026-08-25'): Flow => ({
  date,
  total: 100,
  nodes: [
    { name: 'walk-in', stage: 'mode' }, { name: 'ambulance-referred', stage: 'mode' },
    { name: '2', stage: 'level' }, { name: '4', stage: 'level' }, { name: 'ABSTAIN', stage: 'level' },
    { name: 'Emergency/Casualty', stage: 'department' }, { name: 'General Medicine', stage: 'department' }, { name: 'none', stage: 'department' },
  ],
  links: [
    { source: 0, target: 3, value: 80 }, { source: 0, target: 4, value: 10 }, { source: 1, target: 2, value: 10 },
    { source: 2, target: 5, value: 10 }, { source: 3, target: 6, value: 80 }, { source: 4, target: 7, value: 10 },
  ],
  sources: { mode: 'pack', level: 'pipeline', department: 'pipeline' },
})

const period = (p: string, start: string, end: string, days: number, arrivals: number, partial = false) => ({
  period: p, start, end, days, partial, arrivals, mean_per_day: Math.round((arrivals / days) * 10) / 10, emergencies: Math.round(arrivals * 0.05), abstains: Math.round(arrivals * 0.1), busiest_day: start, busiest_arrivals: 1150,
})

export const mockSummaries = (): Summaries => ({
  weeks: [period('2026-08-03', '2026-08-03', '2026-08-09', 7, 5496), period('2026-08-10', '2026-08-10', '2026-08-16', 7, 5194)],
  months: [period('2026-08', '2026-08-01', '2026-08-31', 29, 22845, true)],
})

export const mockTimes = (filled = true): MeasuredTimes =>
  filled
    ? { date: '2026-08-25', source: 'queue', available: true, reason: '', patients: 12, registration_to_call: { n: 4, median: 7.5, p90: 21 }, call_to_seen: { n: 2, median: 8, p90: 9 }, rooms: [{ room: 'R1', called: 3, consults: 2, median_consult_min: 8 }, { room: 'unassigned', called: 1, consults: 0, median_consult_min: null }] }
    : { date: '2026-08-25', source: 'queue', available: false, reason: 'no calls recorded yet', patients: 3, registration_to_call: { n: 0, median: null, p90: null }, call_to_seen: { n: 0, median: null, p90: null }, rooms: [] }

export const mockSearch = (q: string): VisitSearch => {
  const all = [
    { visit_id: 'OPD-MOCK0001', token_no: 3, level: '2', department: 'Emergency/Casualty', status: 'waiting', arrival_ts: '2026-08-25T10:02:00', complaint: 'chest pain since morning', matched: [], href: '/emergencies?visit=OPD-MOCK0001' },
    { visit_id: 'OPD-MOCK0002', token_no: 4, level: '4', department: 'General Medicine', status: 'called', arrival_ts: '2026-08-25T09:40:00', complaint: 'knee pain', matched: [], href: '/emergencies?visit=OPD-MOCK0002' },
  ]
  const words = q.toLowerCase().split(/\s+/).filter(Boolean)
  const hits = all.flatMap((h) => {
    const m: VisitSearch['hits'][number]['matched'] = []
    if (q.length >= 3 && h.visit_id.toLowerCase().includes(q.toLowerCase())) m.push('visit')
    if (/^#?\d+$/.test(q) && Number(q.replace('#', '')) === h.token_no) m.push('token')
    if (words.length && words.every((w) => h.complaint.includes(w))) m.push('complaint')
    return m.length ? [{ ...h, matched: m }] : []
  })
  return { date: '2026-08-25', q, total: hits.length, hits }
}

export function filterAudit(log: AuditEntry[], p: URLSearchParams): AuditFiltered {
  const [action, role, visit, date] = ['action', 'role', 'visit', 'date'].map((k) => p.get(k) ?? '')
  const off = Number(p.get('tz_offset_min') ?? 0)
  const local = (ts: string) => new Date(new Date(ts).getTime() + off * 60_000).toISOString().slice(0, 10)
  const match = log.filter((e) => (!action || e.action === action) && (!role || e.actor_role === role) && (!visit || e.visit_id.toLowerCase().includes(visit.toLowerCase())) && (!date || local(e.ts) === date))
  return { n_entries: log.length, chain_valid: true, matched: match.length, entries: [...match].reverse(), actions: [...new Set(log.map((e) => e.action))].sort(), roles: [...new Set(log.map((e) => e.actor_role))].sort() }
}

export const handlers = [
  http.get('*/api/ops/flow', ({ request }) => HttpResponse.json(mockFlow(new URL(request.url).searchParams.get('date') ?? undefined))),
  http.get('*/api/ops/summaries', () => HttpResponse.json(mockSummaries())),
  http.get('*/api/ops/times', () => HttpResponse.json(mockTimes())),
  http.get('*/api/ops/search', ({ request }) => HttpResponse.json(mockSearch(new URL(request.url).searchParams.get('q') ?? ''))),
  http.get('*/api/ops/audit', async ({ request }) => {
    // The core mock keeps the audit log; ask it (this fetch is handled by MSW too), oldest first.
    const url = new URL(request.url)
    const core = (await (await fetch(new URL('/api/audit?limit=5000', url.origin))).json()) as AuditResponse
    return HttpResponse.json(filterAudit([...core.entries].reverse(), url.searchParams))
  }),
]
