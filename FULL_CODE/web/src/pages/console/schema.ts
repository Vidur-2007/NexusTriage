/** Intake form schema (zod/mini, tree-shakable) mirroring contracts.IntakeRecord; inputs are strings, output is a TriageRequest. */
import * as z from 'zod/mini'
import type { IntakeRecord, TriageRequest } from '@/api/types'

const trimmed = () => z.string().check(z.trim())

const optionalNumber = (label: string) =>
  z.pipe(
    trimmed().check(z.refine((v) => v === '' || Number.isFinite(Number(v)), `${label}: enter a number`)),
    z.transform((v) => (v === '' ? null : Number(v))),
  )

export const ARRIVAL_MODES = ['walk-in', 'brought by family', 'ambulance-referred'] as const

export const intakeSchema = z.pipe(
  z.object({
    age_years: z.pipe(
      trimmed().check(
        z.minLength(1, 'Age is required'),
        z.refine((v) => v === '' || (/^\d+$/.test(v) && Number(v) <= 120), 'Age: whole years, 0–120'),
      ),
      z.transform(Number),
    ),
    age_months: z.pipe(
      trimmed().check(z.refine((v) => v === '' || (/^\d+$/.test(v) && Number(v) <= 23), 'Months: 0–23')),
      z.transform((v) => (v === '' ? null : Number(v))),
    ),
    sex: z.enum(['M', 'F', 'Other'], { error: 'Choose a sex' }),
    pregnant: z.enum(['Y', 'N', 'unknown', '']),
    arrival_mode: z.enum(ARRIVAL_MODES, { error: 'Choose how the patient arrived' }),
    bp_systolic: optionalNumber('BP systolic'),
    bp_diastolic: optionalNumber('BP diastolic'),
    pulse_bpm: optionalNumber('Pulse'),
    temp_c: optionalNumber('Temperature'),
    spo2_pct: optionalNumber('SpO2'),
    chief_complaint: z.string(),
    known_conditions: z.string(),
    current_medications: z.string(),
  }),
  z.transform(
    (v): TriageRequest => ({
      ...v,
      age_months: v.age_years < 2 ? v.age_months : null,
      pregnant: showsPregnancy(v.sex, v.age_years) && v.pregnant ? v.pregnant : null,
      chief_complaint: v.chief_complaint.trim() || null,
      known_conditions: v.known_conditions.trim() || null,
      current_medications: v.current_medications.trim() || null,
    }),
  ),
)

export type IntakeInput = z.input<typeof intakeSchema>

/** Pregnancy field only for F 15–49 (Part D spec, Console). */
export function showsPregnancy(sex: string, ageYears: number): boolean {
  return sex === 'F' && ageYears >= 15 && ageYears <= 49
}

export const EMPTY_FORM: IntakeInput = {
  age_years: '',
  age_months: '',
  sex: '' as IntakeInput['sex'],
  pregnant: '',
  arrival_mode: '' as IntakeInput['arrival_mode'],
  bp_systolic: '',
  bp_diastolic: '',
  pulse_bpm: '',
  temp_c: '',
  spo2_pct: '',
  chief_complaint: '',
  known_conditions: '',
  current_medications: '',
}

const s = (v: number | string | null | undefined) => (v == null ? '' : String(v))

export function toFormValues(rec: IntakeRecord | TriageRequest): IntakeInput {
  return {
    age_years: s(rec.age_years),
    age_months: s(rec.age_months),
    sex: rec.sex,
    pregnant: rec.pregnant ?? '',
    arrival_mode: rec.arrival_mode,
    bp_systolic: s(rec.bp_systolic),
    bp_diastolic: s(rec.bp_diastolic),
    pulse_bpm: s(rec.pulse_bpm),
    temp_c: s(rec.temp_c),
    spo2_pct: s(rec.spo2_pct),
    chief_complaint: rec.chief_complaint ?? '',
    known_conditions: rec.known_conditions ?? '',
    current_medications: rec.current_medications ?? '',
  }
}
