/**
 * F44/F46/F48 on the mock API: an empty medicine check that keeps the allergy text, a minimal FHIR bundle,
 * and no prescription reading (the mock has no LLM layer). Owner: L1.
 */
import { http, HttpResponse } from 'msw'
import type { MedsCheck } from '@/api/features/l1-meds'

const api = (path: string) => `*/api${path}`
const allergies = new Map<string, string>()
const check = (id: string): MedsCheck => ({ allergies: allergies.get(id) ?? '', medicines: [], highlights: [] })

export const handlers = [
  http.get(api('/quality/:id/meds'), ({ params }) => HttpResponse.json(check(String(params.id)))),
  http.put(api('/visits/:id/allergies'), async ({ params, request }) => {
    const body = (await request.json()) as { allergies: string }
    allergies.set(String(params.id), body.allergies.trim())
    return HttpResponse.json(check(String(params.id)))
  }),
  http.get(api('/visits/:id/fhir'), ({ params }) =>
    HttpResponse.json({ resourceType: 'Bundle', type: 'collection', entry: [{ fullUrl: 'urn:uuid:mock-patient', resource: { resourceType: 'Patient', id: 'mock-patient', gender: 'unknown' } }], meta: { tag: [{ display: `mock export of ${String(params.id)}` }] } }),
  ),
  http.post(api('/quality/prescription'), () => HttpResponse.json({ detail: 'mock API: no LLM vision layer' }, { status: 503 })),
]
