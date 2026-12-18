/**
 * F1 alerts on the mock API. The mock queue (mocks/handlers.ts) holds the levels; alerts are derived from
 * it on each request (Level 1/2/ABSTAIN items), timed from arrival on the browser clock, with the same
 * timeouts as config/features/alerts.yaml. Acknowledgements are kept here. Owner: L1.
 */
import { delay, http, HttpResponse } from 'msw'
import type { Alert, AlertList, AlertStats, AlertView } from '@/api/features/l1-alerts'
import type { QueueItem } from '@/api/types'

const SEVERITY: Record<string, Alert['severity']> = { '1': 'critical', '2': 'high', ABSTAIN: 'nurse' }
const TIMEOUT_S = { critical: 30, high: 120, nurse: 180 }
const ESCALATE_TO = { critical: 'doctor on duty', high: 'doctor on duty', nurse: 'senior nurse' }
const api = (path: string) => `*/api${path}`

const ids = new Map<string, number>()
const acks = new Map<number, { at: number; role: string }>()

function toAlert(item: QueueItem, now: number): AlertView | null {
  const severity = SEVERITY[String(item.level)]
  if (!severity) return null
  if (!ids.has(item.visit_id)) ids.set(item.visit_id, ids.size + 1)
  const id = ids.get(item.visit_id)!
  // Mock items carry naive local times; a just-triaged item arrived "now".
  const raised = Math.min(new Date(item.arrival_ts).getTime(), now)
  const deadline = raised + TIMEOUT_S[severity] * 1000
  const ack = acks.get(id)
  const escalated = !ack ? now >= deadline : ack.at >= deadline
  const status: Alert['status'] = ack ? 'acked' : escalated ? 'escalated' : 'open'
  const iso = (ms: number) => new Date(ms).toISOString().slice(0, 19)
  return {
    id, visit_id: item.visit_id, level: String(item.level), severity, status, raised_at: iso(raised), deadline: iso(deadline),
    timeout_s: TIMEOUT_S[severity], escalate_to: ESCALATE_TO[severity], acked_at: ack ? iso(ack.at) : null, acked_role: ack?.role ?? '',
    ack_s: ack ? (ack.at - raised) / 1000 : null, escalated_at: escalated ? iso(deadline) : null, simulated: false,
    red_flags: item.red_flags, department: item.department, remaining_s: status === 'open' ? (deadline - now) / 1000 : null,
  }
}

async function alertsNow(): Promise<AlertView[]> {
  const queue = (await (await fetch('/api/queue')).json()) as QueueItem[]
  const now = Date.now()
  return queue.flatMap((i) => toAlert(i, now) ?? []).sort((a, b) => b.id - a.id)
}

export const handlers = [
  http.get(api('/alerts'), async ({ request }) => {
    const url = new URL(request.url)
    const status = url.searchParams.get('status') ?? 'open'
    const visit = url.searchParams.get('visit_id')
    let alerts = await alertsNow()
    if (status === 'open') alerts = alerts.filter((a) => a.status === 'open' || a.status === 'escalated')
    if (visit) alerts = alerts.filter((a) => a.visit_id === visit)
    await delay(30)
    return HttpResponse.json({ now: new Date().toISOString().slice(0, 19), alerts } satisfies AlertList)
  }),
  http.post(api('/alerts/:id/ack'), async ({ params, request }) => {
    const id = Number(params.id)
    const { role } = (await request.json()) as { role: string }
    const alert = (await alertsNow()).find((a) => a.id === id)
    if (!alert) return HttpResponse.json({ detail: `alert ${id} not found` }, { status: 404 })
    if (alert.status === 'acked' || alert.status === 'closed') return HttpResponse.json({ detail: `alert ${id} is already ${alert.status}` }, { status: 409 })
    acks.set(id, { at: Date.now(), role })
    return HttpResponse.json((await alertsNow()).find((a) => a.id === id))
  }),
  http.get(api('/alerts/stats'), async () => {
    const all = await alertsNow()
    const acked = all.flatMap((a) => (a.ack_s == null ? [] : [a.ack_s])).sort((x, y) => x - y)
    const q = (p: number) => (acked.length ? acked[Math.min(acked.length - 1, Math.floor(p * acked.length))]! : null)
    const block = { n: all.length, n_acked: acked.length, n_escalated: all.filter((a) => a.escalated_at).length, ack_median_s: q(0.5), ack_p90_s: q(0.9) }
    const stats: AlertStats = { ...block, by_severity: {}, simulated_share: 0, real: block, simulated: { n: 0, n_acked: 0, n_escalated: 0, ack_median_s: null, ack_p90_s: null } }
    return HttpResponse.json(stats)
  }),
]
