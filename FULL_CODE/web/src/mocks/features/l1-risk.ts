/**
 * F27/F28 on the mock API: vital bands for adults and children (a short copy of the config/rules.yaml
 * thresholds), risk badges from the mock's stored form, and no visit history (the mock keeps no
 * triage_history, so the deterioration block stays hidden on mocks). Owner: L1.
 */
import { http, HttpResponse } from 'msw'
import type { Bands, RiskBadge, VitalBands } from '@/api/features/l1-risk'
import type { IntakeRecord } from '@/api/types'

const api = (path: string) => `*/api${path}`
const z = (low: number, high: number, zone: 'red' | 'amber', rule_id: string): Bands['zones'][number] => ({ low, high, zone, rule_id, primer_ref: zone === 'red' ? 'Primer 3B' : 'Primer 3C' })
const b = (plausible: [number, number], normal: [number, number], zones: Bands['zones']): Bands => ({ plausible, normal, zones })

function bands(age: number, pregnant: boolean): VitalBands {
  const child = age < 16
  return {
    bp_systolic: b([20, 260], [age >= 10 ? 90 : 70 + 2 * Math.floor(age), pregnant ? 140 : 220], [z(20, age >= 10 ? 90 : 70 + 2 * Math.floor(age), 'red', 'B.SBP_LE_90'), ...(pregnant ? [z(140, 159, 'amber', 'C.PREG_SBP_140_159'), z(160, 260, 'red', 'B.PREG_SBP_GE_160')] : [])]),
    bp_diastolic: b([20, 260], pregnant ? [20, 90] : [20, 260], pregnant ? [z(90, 109, 'amber', 'C.PREG_DBP_90_109'), z(110, 260, 'red', 'B.PREG_DBP_GE_110')] : []),
    pulse_bpm: child ? b([25, 250], [60, age < 3 ? 160 : 140], [z(25, 60, 'red', 'A.HR_LT_60_UNDER_8'), z(age < 3 ? 160 : 140, 250, 'red', 'B.HR_CHILD')]) : b([25, 250], [40, 111], [z(25, 40, 'red', 'B.HR_ADULT_LE_40'), z(111, 130, 'amber', 'C.HR_ADULT_111_130'), z(131, 250, 'red', 'B.HR_ADULT_GE_131')]),
    temp_c: b([30, 45], [35, 39.1], [z(30, 35, 'red', 'B.TEMP_LE_35'), z(39.1, 45, 'amber', 'C.TEMP_GE_39_1')]),
    spo2_pct: b([50, 100], [93, 100], [z(50, 92, 'red', 'B.SPO2_LT_92'), z(92, 93, 'amber', 'C.SPO2_92_93')]),
  }
}

export const handlers = [
  http.get(api('/reference/vital-bands'), ({ request }) => {
    const q = new URL(request.url).searchParams
    const months = q.get('age_months')
    const age = months != null ? Number(months) / 12 : Number(q.get('age_years') ?? 30)
    return HttpResponse.json(bands(age, q.get('pregnant') === 'true'))
  }),
  http.get(api('/quality/:visitId/risk'), async ({ params }) => {
    const res = await fetch(`/api/queue/${String(params.visitId)}/record`)
    if (!res.ok) return HttpResponse.json({ detail: 'no stored form' }, { status: 404 })
    const r = (await res.json()) as IntakeRecord
    const age = r.age_months != null ? r.age_months / 12 : r.age_years
    const out: RiskBadge[] = []
    if (age < 0.25) out.push({ code: 'infant', label: 'Infant under 3 months' })
    else if (age < 5) out.push({ code: 'child', label: 'Child under 5' })
    if (age >= 65) out.push({ code: 'elderly', label: `Elderly (${age} y)` })
    if (r.pregnant === 'Y') out.push({ code: 'pregnant', label: 'Pregnant' })
    if (r.arrival_mode === 'ambulance-referred') out.push({ code: 'ambulance', label: 'Ambulance-referred' })
    return HttpResponse.json(out)
  }),
  http.get(api('/visits/:visitId/history'), () => HttpResponse.json({ detail: 'mock API keeps no triage history' }, { status: 404 })),
]
