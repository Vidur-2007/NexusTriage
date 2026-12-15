/**
 * Mock triage for forms that aren't demo cases: a tiny stand-in for the pipeline so the console works
 * offline. It is NOT the clinical logic (the server is the source of truth); it only produces plausible,
 * correctly shaped results.
 */
import type { IntakeRecord, LevelOrAbstain, RuleHit, TriageRequest, TriageResult } from '@/api/types'
import { cleanVitals } from '@/lib/vitals'
import { buildResult } from './fixtures/build'
import { demoCases, demoResults } from './fixtures/demo'

const JUNK = new Set(['', 'opd', 'na', 'n/a', 'none', 'nil', 'checkup', 'check up', 'follow up', '-', '.'])

let counter = 0
export function newVisitId(): string {
  counter += 1
  return `OPD-M${String(Date.now() % 1_000_000).padStart(6, '0')}${counter % 10}`
}

export function toRecord(req: TriageRequest): IntakeRecord {
  return { ...req, visit_id: req.visit_id ?? newVisitId(), arrival_ts: req.arrival_ts ?? new Date().toISOString().slice(0, 19) }
}

function demoMatch(rec: IntakeRecord): TriageResult | undefined {
  const i = demoCases.findIndex(
    (c) =>
      (c.record.chief_complaint ?? '') === (rec.chief_complaint ?? '') &&
      c.record.age_years === rec.age_years &&
      (c.record.spo2_pct ?? null) === (rec.spo2_pct ?? null) &&
      (c.record.temp_c ?? null) === (rec.temp_c ?? null) &&
      (c.record.bp_systolic ?? null) === (rec.bp_systolic ?? null) &&
      (c.record.pulse_bpm ?? null) === (rec.pulse_bpm ?? null),
  )
  return i >= 0 ? structuredClone(demoResults[i]!) : undefined
}

function ageYears(rec: IntakeRecord): number {
  return rec.age_months != null ? rec.age_months / 12 : rec.age_years
}

function rules(rec: IntakeRecord, v: ReturnType<typeof cleanVitals>): RuleHit[] {
  const age = ageYears(rec)
  const val = (n: keyof typeof v.readings) => v.readings[n].value
  const hits: RuleHit[] = []
  const add = (rule_id: string, max_level: 1 | 2 | 3 | 4, reason: string, primer_ref: string, inputs: RuleHit['inputs']) =>
    hits.push({ rule_id, max_level, reason, primer_ref, inputs })
  const spo2 = val('spo2_pct'), sbp = val('bp_systolic'), hr = val('pulse_bpm'), t = val('temp_c')
  if (spo2 != null && spo2 < 85) add('A.SPO2_LT_85', 1, `SpO2 ${spo2} < 85 → Level 1`, 'Primer 3A', { spo2_pct: spo2 })
  if (sbp != null && age >= 10 && sbp < 80) add('A.SBP_LT_80', 1, `Systolic BP ${sbp} < 80 at age ≥ 10 → Level 1`, 'Primer 3A', { bp_systolic: sbp })
  if (spo2 != null && spo2 < 92) add('B.SPO2_LT_92', 2, `SpO2 ${spo2} < 92 → at least Level 2`, 'Primer 3B', { spo2_pct: spo2 })
  if (sbp != null && age >= 10 && sbp <= 90) add('B.SBP_LE_90', 2, `Systolic BP ${sbp} ≤ 90 at age ≥ 10 → at least Level 2`, 'Primer 3B', { bp_systolic: sbp })
  if (sbp != null && age >= 16 && sbp >= 220) add('B.SBP_GE_220', 2, `Systolic BP ${sbp} ≥ 220 → at least Level 2`, 'Primer 3B', { bp_systolic: sbp })
  if (hr != null && age >= 16 && hr >= 131) add('B.HR_ADULT_GE_131', 2, `Heart rate ${hr} ≥ 131 (adult) → at least Level 2`, 'Primer 3B (NEWS2)', { pulse_bpm: hr })
  if (t != null && age < 0.25 && t >= 38) add('B.INFANT_FEVER_GE_38', 2, `Temperature ${t} °C ≥ 38 under 3 months → at least Level 2`, 'Primer 3B / 4', { temp_c: t })
  if (t != null && t <= 35) add('B.TEMP_LE_35', 2, `Temperature ${t} °C ≤ 35.0 → at least Level 2`, 'Primer 3B', { temp_c: t })
  if (spo2 != null && spo2 >= 92 && spo2 <= 93) add('C.SPO2_92_93', 3, `SpO2 ${spo2} in 92–93 → at least Level 3`, 'Primer 3C', { spo2_pct: spo2 })
  if (t != null && age >= 0.25 && t >= 39.1) add('C.TEMP_GE_39_1', 3, `Temperature ${t} °C ≥ 39.1 → at least Level 3`, 'Primer 3C', { temp_c: t })
  if (hr != null && age >= 16 && hr >= 111 && hr <= 130) add('C.HR_ADULT_111_130', 3, `Heart rate ${hr} in 111–130 (adult) → at least Level 3`, 'Primer 3C (NEWS2)', { pulse_bpm: hr })
  if (age < 0.25) add('D.INFANT_NEVER_L5', 4, 'Infant under 3 months is never Level 5 → at least Level 4', 'Primer 3D', { age_years: age })
  return hits
}

export function mockTriage(req: TriageRequest): TriageResult {
  const rec = toRecord(req)
  const demo = demoMatch(rec)
  if (demo) return { ...demo, visit_id: rec.visit_id }

  const vitals = cleanVitals(rec)
  const complaint = (rec.chief_complaint ?? '').trim()
  const junk = JUNK.has(complaint.toLowerCase())
  if (junk && vitals.usable_count === 0) {
    const r = buildResult({
      record: rec, level: 'ABSTAIN', department: '', vitals, pEmergency: 0.019, costs: {}, confidence: null, band: 'Low',
      decisionReason: `Cannot assess: no usable complaint and ${vitals.usable_count} usable vital(s)`,
      reasons: [`Cannot assess: no usable complaint and ${vitals.usable_count} usable vital(s)`],
      gate: { assessable: false, reason: `no usable complaint and ${vitals.usable_count} usable vital(s)` },
    })
    r.decision.allowed_options = ['ABSTAIN']
    return r
  }
  const hits = rules(rec, vitals)
  const floor = hits.length ? Math.min(...hits.map((h) => h.max_level)) : 5
  const p = rec.arrival_mode === 'ambulance-referred' ? 0.3 : rec.arrival_mode === 'brought by family' ? 0.16 : 0.04
  const options = ['1', '2', '3', '4', '5'].filter((o) => Number(o) <= floor)
  const costOf = (o: string) => Math.round((Math.abs(Number(o) - Math.max(2, Math.min(floor, 4))) * 0.4 + 0.12 + (o === '1' ? 0.4 : 0)) * 100) / 100
  const costs: Record<string, number> = Object.fromEntries(options.map((o) => [o, costOf(o)]))
  if (floor >= 2) costs.ABSTAIN = 1.47
  const best = Object.entries(costs).sort((a, b) => a[1] - b[1])[0]!
  const level: LevelOrAbstain = best[0] === 'ABSTAIN' ? 'ABSTAIN' : (Number(best[0]) as 1 | 2 | 3 | 4 | 5)
  const second = Object.entries(costs).sort((a, b) => a[1] - b[1])[1]
  const reason = hits.some((h) => h.max_level === 1)
    ? 'Level-1 rule fired'
    : `Level ${best[0]} cheapest: ${best[1].toFixed(2)}${second ? ` vs ${second[0] === 'ABSTAIN' ? 'ABSTAIN' : `Level ${second[0]}`} at ${second[1].toFixed(2)}` : ''}`
  return buildResult({
    record: rec, level, department: typeof level === 'number' && level <= 2 ? 'Emergency/Casualty' : level === 'ABSTAIN' ? '' : 'General Medicine',
    vitals, hits, pEmergency: floor <= 2 ? Math.max(p, 0.6) : p, costs, decisionReason: reason,
    reasons: [...hits.map((h) => h.reason), reason], band: hits.length ? 'High' : 'Medium',
    shap: [
      { feature: rec.arrival_mode, value: rec.arrival_mode === 'walk-in' ? -0.41 : 0.38 },
      { feature: `age ${Math.round(ageYears(rec))}`, value: ageYears(rec) > 60 ? 0.3 : -0.12 },
    ],
    latency: 30 + Math.round(Math.random() * 15),
  })
}
