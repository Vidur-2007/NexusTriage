/**
 * F10 on the mock API: a shortened report from the mock's stored form (missing vitals, short complaint,
 * BP order). The real one also uses the pipeline's vital states, junk detection, language and the
 * similar-case index (unusual input). Owner: L1.
 */
import { http, HttpResponse } from 'msw'
import type { QualityItem, QualityReport } from '@/api/features/l1-quality'
import type { IntakeRecord } from '@/api/types'

const api = (path: string) => `*/api${path}`
const VITALS: Array<[string, string[]]> = [['BP', ['bp_systolic', 'bp_diastolic']], ['pulse', ['pulse_bpm']], ['temperature', ['temp_c']], ['SpO2', ['spo2_pct']]]

export const handlers = [
  http.get(api('/quality/:visitId'), async ({ params }) => {
    const id = String(params.visitId)
    const res = await fetch(`/api/queue/${id}/record`)
    if (!res.ok) return HttpResponse.json({ detail: `${id} has no stored triage and intake record` }, { status: 404 })
    const r = (await res.json()) as IntakeRecord & Record<string, unknown>
    const items: QualityItem[] = []
    for (const [label, fields] of VITALS)
      if (fields.some((f) => r[f] == null)) items.push({ code: `Q.MISSING.${fields[0]}`, severity: 'warn', message: `${label} not recorded`, penalty: 10, fields })
    const words = (r.chief_complaint ?? '').trim().split(/\s+/).filter(Boolean).length
    if (words > 0 && words < 3) items.push({ code: 'Q.COMPLAINT_SHORT', severity: 'warn', message: 'Complaint is very short: a few more words help', penalty: 10, fields: ['chief_complaint'] })
    const contradictions = r.bp_systolic != null && r.bp_diastolic != null && r.bp_diastolic >= r.bp_systolic
      ? [{ id: 'C.BP_ORDER', message: `Diastolic ${r.bp_diastolic} is not below systolic ${r.bp_systolic}`, fields: ['bp_systolic', 'bp_diastolic'] }]
      : []
    for (const c of contradictions) items.push({ code: c.id, severity: 'warn', message: c.message, penalty: 10, fields: c.fields })
    const score = Math.max(0, 100 - items.reduce((n, i) => n + i.penalty, 0))
    const report: QualityReport = {
      visit_id: id, score, band: score >= 80 ? 'good' : score >= 50 ? 'check' : 'poor', items, contradictions,
      ood: { similarity: null, threshold: 0.442, unusual: false, note: 'mock API: no similar-case index' },
    }
    return HttpResponse.json(report)
  }),
]
