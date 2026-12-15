import { EMPTY_FORM, intakeSchema, showsPregnancy, toFormValues } from './schema'

const base = { ...EMPTY_FORM, age_years: '40', sex: 'M' as const, arrival_mode: 'walk-in' as const }

describe('intake schema (mirrors IntakeRecord)', () => {
  it('requires age, sex and arrival mode', () => {
    const r = intakeSchema.safeParse(EMPTY_FORM)
    expect(r.success).toBe(false)
    const paths = r.error!.issues.map((i) => i.path[0])
    expect(paths).toEqual(expect.arrayContaining(['age_years', 'sex', 'arrival_mode']))
  })
  it('turns blank vitals into null and keeps implausible numbers for the server to judge', () => {
    const r = intakeSchema.parse({ ...base, spo2_pct: '999', pulse_bpm: '' })
    expect(r.spo2_pct).toBe(999)
    expect(r.pulse_bpm).toBeNull()
  })
  it('rejects non-numeric vitals and ages over 120', () => {
    expect(intakeSchema.safeParse({ ...base, temp_c: 'hot' }).success).toBe(false)
    expect(intakeSchema.safeParse({ ...base, age_years: '121' }).success).toBe(false)
  })
  it('keeps months only under 2 years and pregnancy only for F 15–49', () => {
    expect(intakeSchema.parse({ ...base, age_years: '0', age_months: '2' }).age_months).toBe(2)
    expect(intakeSchema.parse({ ...base, age_years: '5', age_months: '2' }).age_months).toBeNull()
    expect(intakeSchema.parse({ ...base, sex: 'F', pregnant: 'Y' }).pregnant).toBe('Y')
    expect(intakeSchema.parse({ ...base, sex: 'M', pregnant: 'Y' }).pregnant).toBeNull()
    expect(showsPregnancy('F', 14)).toBe(false)
    expect(showsPregnancy('F', 49)).toBe(true)
  })
  it('round-trips a record through the form', () => {
    const rec = { visit_id: 'X', arrival_ts: '2026-08-25T09:00:00', age_years: 66, sex: 'M' as const, arrival_mode: 'brought by family' as const, bp_systolic: 160, bp_diastolic: 104, chief_complaint: 'pet mein gas' }
    const out = intakeSchema.parse(toFormValues(rec))
    expect(out).toMatchObject({ age_years: 66, bp_systolic: 160, bp_diastolic: 104, spo2_pct: null, chief_complaint: 'pet mein gas' })
  })
})
