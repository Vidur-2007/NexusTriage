/** MSW handlers for F32 (L2): the referral board in memory, with the same transitions as the server. */
import { http, HttpResponse } from 'msw'
import type { BoardConfig, Prefill, Referral, ReferralStatus } from '@/api/features/l2-referrals'
import { mockQueue, tokenOf } from './l2-queue'

const api = (path: string) => `*/api${path}`
const BOARD: BoardConfig = {
  departments: ['Emergency/Casualty', 'General Medicine', 'Paediatrics', 'Obstetrics & Gynaecology', 'General Surgery', 'Orthopaedics', 'ENT', 'Ophthalmology', 'Dermatology', 'Psychiatry', 'Dental', 'Cardiology', 'Pulmonology/Chest & TB'],
  urgencies: ['routine', 'urgent', 'immediate'],
  checklist: ['identity_checked', 'handover_given', 'escort_arranged'],
  ack_warn_min: 15,
  simulated: true,
}
const NEXT: Record<ReferralStatus, ReferralStatus[]> = { sent: ['acknowledged', 'rejected'], acknowledged: ['completed', 'rejected'], completed: [], rejected: [] }
const refs: Referral[] = []
const age = (r: Referral) => (Date.now() - Date.parse(r.created_at)) / 60_000
const view = (r: Referral): Referral => ({ ...r, age_min: Math.round(age(r) * 10) / 10, ack_overdue: r.status === 'sent' && age(r) > BOARD.ack_warn_min })

export const handlers = [
  http.get(api('/referrals/board'), () => HttpResponse.json(BOARD)),
  http.get(api('/referrals/prefill/:visitId'), async ({ params, request }) => {
    const item = (await mockQueue(request.url)).find((i) => i.visit_id === params.visitId)
    const reason = new URL(request.url).searchParams.get('reason') ?? ''
    const body: Prefill = { note: [`Triage: Level ${String(item?.level ?? '?')}, ${item?.department ?? ''}`, `Reason for referral: ${reason}`].join('\n'), source: 'triage' }
    return HttpResponse.json(body)
  }),
  http.get(api('/referrals'), () => HttpResponse.json([...refs].reverse().map(view))),
  http.post(api('/referrals'), async ({ request }) => {
    const b = (await request.json()) as { visit_id: string; to_department: string; urgency: string; reason: string; note: string; role?: string }
    const item = (await mockQueue(request.url)).find((i) => i.visit_id === b.visit_id)
    if (!item) return HttpResponse.json({ detail: `${b.visit_id} is not in the queue` }, { status: 404 })
    const now = new Date().toISOString()
    const r: Referral = {
      id: refs.length + 1, visit_id: b.visit_id, token: tokenOf(b.visit_id), from_department: item.department, to_department: b.to_department,
      urgency: b.urgency, reason: b.reason, note: b.note, status: 'sent', created_at: now, updated_at: now, age_min: 0, ack_overdue: false,
      checklist: {}, history: [{ status: 'sent', at: now, role: b.role ?? 'doctor', reason: '' }], simulated: true,
    }
    refs.push(r)
    return HttpResponse.json(view(r))
  }),
  http.post(api('/referrals/:id/status'), async ({ params, request }) => {
    const b = (await request.json()) as { status: ReferralStatus; reason?: string; checklist?: Record<string, boolean>; role?: string }
    const r = refs.find((x) => x.id === Number(params.id))
    if (!r) return HttpResponse.json({ detail: 'no such referral' }, { status: 404 })
    if (!NEXT[r.status].includes(b.status)) return HttpResponse.json({ detail: `a ${r.status} referral cannot become ${b.status}` }, { status: 409 })
    if (b.status === 'rejected' && !b.reason?.trim()) return HttpResponse.json({ detail: 'a rejection needs a reason' }, { status: 422 })
    const missing = BOARD.checklist.filter((k) => !b.checklist?.[k])
    if (b.status === 'completed' && missing.length) return HttpResponse.json({ detail: `tick the transfer checklist first: ${missing.join(', ')}` }, { status: 422 })
    const now = new Date().toISOString()
    r.status = b.status
    r.updated_at = now
    r.history.push({ status: b.status, at: now, role: b.role ?? 'nurse', reason: b.reason ?? '' })
    if (b.status === 'completed') r.checklist = Object.fromEntries(BOARD.checklist.map((k) => [k, true]))
    return HttpResponse.json(view(r))
  }),
]
