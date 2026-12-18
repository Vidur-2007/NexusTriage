/** F27 risk badges and vital bands, F28 visit history (backend api/reference.py, quality.py, emergency.py). Owner: L1. */
import { useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'

export type BandVital = 'bp_systolic' | 'bp_diastolic' | 'pulse_bpm' | 'temp_c' | 'spo2_pct'

export interface Zone {
  low: number
  high: number
  zone: 'red' | 'amber'
  rule_id: string
  primer_ref: string
}
export interface Bands {
  plausible: [number, number]
  zones: Zone[]
  /** The gap between the zones: "normal for age". Equal to `plausible` when no rule covers the vital. */
  normal: [number, number]
}
export type VitalBands = Record<BandVital, Bands>

export interface RiskBadge {
  code: string
  label: string
}

export interface HistoryEntry {
  at: string
  source: string
  level: string
  red_flags: string[]
  vitals: Partial<Record<BandVital, number | null>>
}
export interface Finding {
  code: string
  vital: string | null
  before: number | null
  after: number | null
  message: string
}
export interface VisitHistory {
  visit_id: string
  entries: HistoryEntry[]
  findings: Finding[]
  since: string | null
}

export function useVitalBands(ageYears: number | null, ageMonths: number | null, pregnant: boolean) {
  const params = new URLSearchParams({ age_years: String(ageYears ?? 0), pregnant: String(pregnant) })
  if (ageMonths != null) params.set('age_months', String(ageMonths))
  return useQuery({
    queryKey: ['vital-bands', ageYears, ageMonths, pregnant],
    queryFn: () => get<VitalBands>(`/reference/vital-bands?${params.toString()}`),
    enabled: ageYears != null,
    staleTime: Infinity,
    retry: false,
  })
}

export const useRiskBadges = (visitId: string) =>
  useQuery({ queryKey: ['risk', visitId], queryFn: () => get<RiskBadge[]>(`/quality/${encodeURIComponent(visitId)}/risk`), retry: false })

export const useVisitHistory = (visitId: string, version: string | number) =>
  useQuery({ queryKey: ['visit-history', visitId, version], queryFn: () => get<VisitHistory>(`/visits/${encodeURIComponent(visitId)}/history`), retry: false })

/** What the zone bar spans (presentation only; the bands themselves come from rules.yaml). */
export const BAR_RANGE: Record<BandVital, [number, number]> = {
  bp_systolic: [50, 230], bp_diastolic: [30, 130], pulse_bpm: [30, 200], temp_c: [34, 41], spo2_pct: [80, 100],
}

/** The zone a value falls in: red wins over amber; null = normal. */
export function zoneOf(bands: Bands, value: number): Zone | null {
  const hits = bands.zones.filter((z) => value >= z.low && value <= z.high)
  return hits.find((z) => z.zone === 'red') ?? hits[0] ?? null
}

/** Whether any rule covers the vital at this age (otherwise there is no "normal for age" to show). */
export const hasRule = (bands: Bands) => bands.zones.length > 0

/** F27 pregnancy prompts: each appends a phrase the lexicon reads (checked like F13); BP rings the fields. */
export const PREGNANCY_PROMPTS = [
  { id: 'headache', append: 'severe headache' },
  { id: 'vision', append: 'blurred vision' },
  { id: 'bleeding', append: 'bleeding per vagina in pregnancy' },
  { id: 'movement', append: 'baby movements reduced' },
  { id: 'bp', append: null },
] as const
