/**
 * F2 handover on the mock API: a shortened summary built from the mock's stored form and queue item (the
 * real one also reads cleaned vitals, flag phrases and fired rules from the pipeline). Owner: L1.
 */
import { http, HttpResponse } from 'msw'
import type { Handover } from '@/api/features/l1-handover'
import type { IntakeRecord, QueueItem } from '@/api/types'

const api = (path: string) => `*/api${path}`
const show = (v: number | null | undefined, unit = '') => (v == null ? 'missing' : `${v}${unit}`)

export const handlers = [
  http.get(api('/queue/:visitId/handover'), async ({ params }) => {
    const id = String(params.visitId)
    const rec = await fetch(`/api/queue/${id}/record`)
    if (!rec.ok) return HttpResponse.json({ detail: `${id} has no stored triage and intake record` }, { status: 404 })
    const r = (await rec.json()) as IntakeRecord
    const item = ((await (await fetch('/api/queue')).json()) as QueueItem[]).find((i) => i.visit_id === id)
    const level = item ? String(item.level) : '?'
    const lines = [
      `${r.age_years} ${r.sex}, ${r.arrival_mode}${item ? `, waiting ${Math.round(item.waited_min)} min` : ''}`,
      `C/O: "${r.chief_complaint ?? ''}"`,
      `Red flags: ${item?.red_flags.join(', ') || 'none'}`,
      `Vitals: BP ${r.bp_systolic != null && r.bp_diastolic != null ? `${r.bp_systolic}/${r.bp_diastolic}` : 'missing'}, HR ${show(r.pulse_bpm)}, T ${show(r.temp_c, ' °C')}, SpO2 ${show(r.spo2_pct, '%')}`,
      'Rules fired: (mock API: see the result card)',
      `Suggested: ${level === 'ABSTAIN' ? 'ABSTAIN, nurse to assess now' : `Level ${level}, ${item?.department ?? ''}`}`,
      `Known: ${r.known_conditions || 'none recorded'} · Meds: ${r.current_medications || 'none recorded'}`,
    ]
    return HttpResponse.json({ visit_id: id, lines, text: lines.join('\n'), generated_at: new Date().toISOString().slice(0, 19) } satisfies Handover)
  }),
]
