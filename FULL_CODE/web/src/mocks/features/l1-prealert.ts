/**
 * F29/F40 on the mock API: the machine rules for the offline cache (the backend-written agreement file),
 * and an in-memory list of ambulance pre-alerts. Owner: L1.
 */
import { http, HttpResponse } from 'msw'
import type { Prealert, PrealertIn } from '@/api/features/l1-prealert'
import agreement from '@/lib/offline/agreement.json'

const api = (path: string) => `*/api${path}`
const store: Prealert[] = []
const iso = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 19)

export const handlers = [
  http.get(api('/reference/offline-rules'), () => HttpResponse.json({ config_hash: 'mock', ...agreement.offline_rules })),
  http.get(api('/prealerts'), ({ request }) => {
    const all = new URL(request.url).searchParams.get('status') === 'all'
    const list = store.filter((p) => all || p.status === 'en_route').sort((a, b) => a.eta_at.localeCompare(b.eta_at))
    return HttpResponse.json({ now: iso(new Date()), prealerts: list })
  }),
  http.get(api('/prealerts/:id'), ({ params }) => {
    const p = store.find((x) => x.id === Number(params.id))
    return p ? HttpResponse.json(p) : HttpResponse.json({ detail: `no pre-alert ${String(params.id)}` }, { status: 404 })
  }),
  http.post(api('/prealerts'), async ({ request }) => {
    const { role, ...body } = (await request.json()) as PrealertIn
    void role
    const now = new Date()
    const p: Prealert = { ...body, id: store.length + 1, status: 'en_route', created_at: iso(now), eta_at: iso(new Date(now.getTime() + body.eta_min * 60_000)), arrived_at: null }
    store.push(p)
    return HttpResponse.json(p, { status: 201 })
  }),
  http.post(api('/prealerts/:id/arrived'), ({ params }) => {
    const p = store.find((x) => x.id === Number(params.id))
    if (!p) return HttpResponse.json({ detail: 'no such pre-alert' }, { status: 404 })
    if (p.status !== 'arrived') Object.assign(p, { status: 'arrived', arrived_at: iso(new Date()) })
    return HttpResponse.json(p)
  }),
]
