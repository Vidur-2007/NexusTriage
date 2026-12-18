/** F7 staffing what-if (L3): the simulation at 1–5 doctors and the staffing table. 2 doctors is the brief. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'
import type { SimulationResponse } from '@/api/types'

export const BRIEF_DOCTORS = 2
export const DOCTOR_COUNTS = [1, 2, 3, 4, 5] as const

export interface StaffingRow {
  doctors: number
  policy: 'fcfs' | 'nexus'
  emergency_median: number
  emergency_p90: number
  all_p90: number
  /** null when the day has no Level 5 patients. */
  level5_median: number | null
  /** Busy / available doctor minutes, opd_start to the last consult. */
  utilisation: number
  simulated: boolean
}

export interface StaffingResponse {
  date: string
  brief_doctors: number
  rows: StaffingRow[]
  reference: StaffingRow
  source: string
}

/** Same cache entry as useSimulation(date) at the brief's 2 doctors. */
export const useSimulationAt = (date: string, doctors: number) =>
  useQuery({
    queryKey: doctors === BRIEF_DOCTORS ? ['simulation', date] : ['simulation', date, doctors],
    queryFn: () => get<SimulationResponse>(doctors === BRIEF_DOCTORS ? `/simulation?date=${date}` : `/simulation?date=${date}&doctors=${doctors}`),
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  })

export const useStaffing = (date: string) =>
  useQuery({ queryKey: ['simulation-staffing', date], queryFn: () => get<StaffingResponse>(`/simulation/staffing?date=${date}`), staleTime: Infinity, retry: 1 })
