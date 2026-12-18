/** F35 digital-twin scenario lab (L3). Every number is simulated over a pack day. */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from '@/api/client'
import type { SimResult } from '@/api/types'

export interface RosterBlock { start: string; end: string; doctors: number }
export interface BreakWindow { start: string; minutes: number; doctors_off: number }
export interface Surge { at: string; n: number }

export interface Scenario {
  name: string
  date: string
  policy: 'fcfs' | 'nexus'
  doctors: number
  roster: RosterBlock[]
  break_window: BreakWindow | null
  arrival_multiplier: number
  seed: number
  surge: Surge | null
  consult_multiplier: number
  open_shift_min: number
  nurses: number
  aging: boolean | null
}

export const defaultScenario = (date: string): Scenario => ({
  name: '', date, policy: 'nexus', doctors: 2, roster: [], break_window: null, arrival_multiplier: 1, seed: 7,
  surge: null, consult_multiplier: 1, open_shift_min: 0, nurses: 0, aging: null,
})

export interface DoctorUse { doctor: number; patients: number; busy_min: number; on_duty_min: number; utilisation: number }
export interface QueuePoint { t: string; waiting_doctor: number; waiting_nurse: number; doctors_on_duty: number }
export interface StageWaits { nurse_median: number; nurse_p90: number; doctor_median: number; doctor_p90: number; bottleneck: 'nurse desk' | 'doctors' }

export interface TwinResult {
  scenario: Scenario
  result: SimResult
  level5_median: number | null
  doctor_hours: number
  utilisation: DoctorUse[]
  stages: StageWaits
  queue: QueuePoint[]
  synthetic_patients: number
  surge_wait_median: number | null
  surge_wait_p90: number | null
  last_consult_end: string
  simulated: true
}

export interface Summary {
  n_patients: number
  emergency_median: number
  emergency_p90: number
  all_p90: number
  level5_median: number | null
  doctor_hours: number
  last_consult_end: string
  bottleneck: string
  synthetic_patients: number
  surge_wait_median: number | null
}

export interface SavedScenario { id: number; created_at: string; scenario: Scenario; summary: Summary; simulated: true }

export interface Candidate { label: string; doctors: number; roster: RosterBlock[]; doctor_hours: number; emergency_p90: number; all_p90: number; meets: boolean }
export interface OptimiseResponse { emergency_p90_max: number; all_p90_max: number; best: Candidate | null; brief: Candidate; candidates: Candidate[]; simulated: true }
export interface TwinConfig { default_date: string; opd_start: string; opd_close: string; nurse_minutes: number; emergency_p90_max: number; all_p90_max: number; brief_doctors: number }

export const useTwinConfig = () => useQuery({ queryKey: ['twin-config'], queryFn: () => get<TwinConfig>('/twin/config'), staleTime: Infinity })

/** Runs whenever the applied scenario changes (cached per scenario). */
export const useTwinRun = (s: Scenario | null) =>
  useQuery({
    queryKey: ['twin-run', s],
    queryFn: () => post<TwinResult>('/twin/run', s),
    enabled: s !== null,
    staleTime: Infinity,
    placeholderData: keepPreviousData,
    retry: false,
  })

export const useSavedScenarios = () => useQuery({ queryKey: ['twin-saved'], queryFn: () => get<SavedScenario[]>('/twin/scenarios') })

export function useSaveScenario() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (scenario: Scenario) => post<SavedScenario>('/twin/scenarios', { scenario }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['twin-saved'] }),
  })
}

export function useDeleteScenario() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => post<SavedScenario>(`/twin/scenarios/${id}/delete`, {}),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['twin-saved'] }),
  })
}

export const useOptimise = () =>
  useMutation({ mutationFn: (body: { scenario: Scenario; all_p90_max: number }) => post<OptimiseResponse>('/twin/optimise', body) })
