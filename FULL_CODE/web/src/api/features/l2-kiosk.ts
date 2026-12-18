/** F16 self-registration kiosk (L2): types, hooks and the kiosk's own strings (the patient picks the language). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import messages from '@/i18n/features/l2-kiosk.json'
import { ARRIVAL_MODES, EMPTY_FORM, type IntakeInput } from '@/pages/console/schema'
import type { Lang } from '@/store/ui'
import { get, post } from '../client'

export interface KioskLabel {
  en: string
  te: string
  hi: string
}

export interface ProblemOption {
  /** intake_form.yaml ticks.problems item key. */
  key: string
  label: KioskLabel
  /** Picking it sends the patient straight to the nurse desk (kiosk.yaml urgent_items). */
  urgent: boolean
}

export interface KioskOptions {
  languages: Lang[]
  problems: ProblemOption[]
  sex: { value: 'M' | 'F' | 'Other'; label: KioskLabel }[]
  age_range: [number, number]
  idle_reset_s: number
  other_max_chars: number
}

export interface DraftIn {
  lang: Lang
  age_years: number
  sex: 'M' | 'F' | 'Other'
  speaker: 'self' | 'family'
  problems: string[]
  other_text: string
  /** F43 placeholder: recorded, not enforced yet. */
  consent: boolean
}

/** What the kiosk shows: never a level. */
export interface Receipt {
  id: number
  code: string
  urgent: boolean
}

/** The console form's fields as strings (nexus/scan/models.py IntakeDraft). */
export interface IntakeDraftFields {
  age_years: string
  age_months: string
  sex: string
  pregnant: string
  arrival_mode: string
  chief_complaint: string
  known_conditions: string
  current_medications: string
  bp_systolic: string
  bp_diastolic: string
  pulse_bpm: string
  temp_c: string
  spo2_pct: string
  weight_kg: string
}

export interface KioskDraft {
  id: number
  code: string
  status: string
  created_at: string
  lang: Lang
  speaker: string
  problems: string[]
  /** English labels in pick order. */
  problem_labels: string[]
  urgent: string[]
  other_text: string
  /** F43: the consent line ticked on the kiosk. */
  consent: boolean
  draft: IntakeDraftFields
}

export const kioskKeys = {
  options: ['l2', 'kiosk', 'options'] as const,
  drafts: ['l2', 'kiosk', 'drafts'] as const,
}

export const useKioskOptions = () =>
  useQuery({ queryKey: kioskKeys.options, queryFn: () => get<KioskOptions>('/kiosk/options'), staleTime: 10 * 60_000 })

export const useCreateDraft = () => useMutation({ mutationFn: (body: DraftIn) => post<Receipt>('/kiosk/drafts', body) })

export const useKioskDrafts = () =>
  useQuery({ queryKey: kioskKeys.drafts, queryFn: () => get<KioskDraft[]>('/kiosk/drafts?status=open'), refetchInterval: 15_000 })

export function useConsumeDraft() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, role }: { id: number; role: string }) => post<KioskDraft>(`/kiosk/drafts/${id}/consume`, { role }),
    onSettled: () => void qc.invalidateQueries({ queryKey: kioskKeys.drafts }),
  })
}

export type KioskKey = keyof (typeof messages)['en']

/** The kiosk's strings in the patient's chosen language (independent of the staff UI language). */
export function ktr(lang: Lang, key: KioskKey, vars: Record<string, string | number> = {}): string {
  const text = (messages[lang] as Partial<Record<KioskKey, string>>)[key] ?? messages.en[key]
  return text.replace(/\{(\w+)\}/g, (m, name: string) => (name in vars ? String(vars[name]) : m))
}

const VITAL_FIELDS = ['bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct'] as const
const oneOf = <T extends string>(v: string, options: readonly T[]): T | '' => ((options as readonly string[]).includes(v) ? (v as T) : '')

/**
 * Console form values from a kiosk draft: vitals empty for the nurse to measure. The rings ask the nurse
 * to check the arrival mode (guessed from "who is answering") and to measure the vitals.
 */
export function draftToForm(d: IntakeDraftFields): { values: IntakeInput; check: string[] } {
  const values: IntakeInput = {
    ...EMPTY_FORM,
    age_years: d.age_years,
    age_months: d.age_months,
    sex: oneOf(d.sex, ['M', 'F', 'Other'] as const) as IntakeInput['sex'],
    pregnant: oneOf(d.pregnant, ['Y', 'N', 'unknown'] as const),
    arrival_mode: oneOf(d.arrival_mode, ARRIVAL_MODES) as IntakeInput['arrival_mode'],
    chief_complaint: d.chief_complaint,
    known_conditions: d.known_conditions,
    current_medications: d.current_medications,
  }
  return { values, check: ['arrival_mode', ...VITAL_FIELDS] }
}

export interface FaqDirection extends KioskLabel {
  department: string
  room: string
  floor: number
}

export interface FaqItem {
  id: string
  q: KioskLabel
  a: KioskLabel
  /** Simulated department locations (status.yaml). */
  departments: FaqDirection[]
}

export const useKioskFaq = () =>
  useQuery({ queryKey: ['l2', 'kiosk', 'faq'], queryFn: () => get<{ items: FaqItem[]; departments_simulated: boolean }>('/kiosk/faq'), staleTime: 10 * 60_000 })
