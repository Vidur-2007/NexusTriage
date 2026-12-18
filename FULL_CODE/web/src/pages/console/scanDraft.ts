/** Paper form scan → intake form values (and which fields to ring amber for the nurse to check). */
import type { FieldGuess, FormScan, VitalName } from '@/api/types'
import { ARRIVAL_MODES, EMPTY_FORM, type IntakeInput } from './schema'

export const BOXES = ['describe', 'medicines'] as const
export type Box = (typeof BOXES)[number]
export type Handwriting = Record<Box, string>

export type Confidence = 'ok' | 'check' | 'notRead' | 'blank'

export const VITALS: VitalName[] = ['bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct']
/** Read from the paper form but not part of the intake form / triage record. */
const NOT_IN_FORM = new Set(['weight_kg'])
const REQUIRED = ['age_years', 'sex', 'arrival_mode'] as const
/** Scan field → the intake field it ends up in. */
const TARGET: Record<string, string> = { days: 'chief_complaint', describe: 'chief_complaint', medicines: 'current_medications' }

/** ≥ 0.8 fine; 0.5–0.8 "check"; < 0.5 or unread "not read"; a group the patient left blank is "blank". */
export function confidenceOf(g: FieldGuess | undefined): Confidence {
  if (!g) return 'ok'
  if (g.value == null) return g.note === 'not marked' && g.confidence >= 0.5 ? 'blank' : 'notRead'
  if (g.confidence < 0.5) return 'notRead'
  if (g.confidence < 0.8) return 'check'
  return 'ok'
}

/** Gemini's handwriting as the server appended it, for the review textbox to start from. */
export function initialHandwriting(scan: FormScan): Handwriting {
  const pick = (box: Box) => (scan.fields[box]?.source === 'gemini' ? (scan.fields[box]?.value ?? '') : '')
  return { describe: pick('describe'), medicines: pick('medicines') }
}

function withoutAppended(text: string, appended: string | null | undefined): string {
  if (!appended) return text
  if (text === appended) return ''
  return text.endsWith(`; ${appended}`) ? text.slice(0, -(appended.length + 2)) : text
}

const join = (a: string, b: string) => [a.trim(), b.trim()].filter(Boolean).join('; ')
const oneOf = <T extends string>(v: string, options: readonly T[]): T | '' => ((options as readonly string[]).includes(v) ? (v as T) : '')

/**
 * Intake form values from a scan. The handwriting textboxes (possibly edited) replace Gemini's appended
 * text. Vitals come from the form's staff section (blank there stays blank). Nothing is submitted.
 */
export function scanToForm(scan: FormScan, handwriting: Handwriting): { values: IntakeInput; check: string[] } {
  const d = scan.draft
  const complaint = join(withoutAppended(d.chief_complaint, gemini(scan, 'describe')), handwriting.describe)
  const meds = join(withoutAppended(d.current_medications, gemini(scan, 'medicines')), handwriting.medicines)
  const values: IntakeInput = {
    ...EMPTY_FORM,
    age_years: d.age_years,
    age_months: d.age_months,
    sex: oneOf(d.sex, ['M', 'F', 'Other'] as const) as IntakeInput['sex'],
    pregnant: oneOf(d.pregnant, ['Y', 'N', 'unknown'] as const),
    arrival_mode: oneOf(d.arrival_mode, ARRIVAL_MODES) as IntakeInput['arrival_mode'],
    chief_complaint: complaint,
    known_conditions: d.known_conditions,
    current_medications: meds,
    bp_systolic: d.bp_systolic,
    bp_diastolic: d.bp_diastolic,
    pulse_bpm: d.pulse_bpm,
    temp_c: d.temp_c,
    spo2_pct: d.spo2_pct,
  }
  const check = new Set<string>()
  for (const [key, g] of Object.entries(scan.fields)) {
    const target = TARGET[key] ?? key
    if (NOT_IN_FORM.has(target)) continue
    // Text the staff typed from the photo is theirs: no ring for it.
    if ((key === 'describe' || key === 'medicines') && handwriting[key] !== initialHandwriting(scan)[key]) continue
    const c = confidenceOf(g)
    if (c === 'check' || c === 'notRead') check.add(target)
  }
  for (const f of REQUIRED) if (!values[f]) check.add(f)
  return { values, check: [...check] }
}

function gemini(scan: FormScan, box: Box): string | null {
  const g = scan.fields[box]
  return g?.source === 'gemini' ? g.value : null
}
