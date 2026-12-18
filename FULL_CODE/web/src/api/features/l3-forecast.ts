/** F36 forecasts, remaining capacity and staffing recommendation (L3). */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'
import type { Candidate } from './l3-twin'

export interface HourValue { hour: number; value: number }

export interface DayForecast {
  date: string
  weekday: string
  profile: string
  session: string | null
  total: number
  hours: HourValue[]
  emergency_share: number
  emergencies: number
  departments: Record<string, number>
  age_groups: Record<string, number>
  actual_total: number | null
  actual_hours: HourValue[] | null
}

export interface DayError { date: string; weekday: string; actual: number; profile: number; last_week: number | null; profile_ape: number; last_week_ape: number | null }
export interface HourError { hour: number; profile_mape: number; last_week_mape: number | null }
export interface Evaluation { train: string; holdout: string; days: DayError[]; hours: HourError[]; profile_mape: number; last_week_mape: number | null; pipeline_hash: string }

export interface Capacity {
  now: string
  close: string
  doctors: number
  waiting: number
  queued_work_min: number
  expected_arrivals: number
  expected_work_min: number
  doctor_min_left: number
  clears_at: string
  closed: boolean
  minutes_after_close: number
  mean_consult_min: number
  casualty_beds: number
  casualty_occupied: number
  casualty_simulated: true
  source: string
}

export interface Recommendation { weekday: string; based_on: string; forecast_total: number; best: Candidate | null; brief: Candidate; line: string; simulated: true }

export const CAPACITY_POLL_MS = 30_000

export const useForecast = (date: string | null) =>
  useQuery({ queryKey: ['forecast', date], queryFn: () => get<DayForecast>(`/forecast${date ? `?date=${date}` : ''}`), placeholderData: keepPreviousData, staleTime: Infinity })
export const useForecastEvaluation = () => useQuery({ queryKey: ['forecast-eval'], queryFn: () => get<Evaluation>('/forecast/evaluation'), staleTime: Infinity })
export const useCapacity = () => useQuery({ queryKey: ['forecast-capacity'], queryFn: () => get<Capacity>('/forecast/capacity'), refetchInterval: CAPACITY_POLL_MS, retry: false })
export const useStaffingRecommendation = () => useQuery({ queryKey: ['forecast-staffing'], queryFn: () => get<Recommendation[]>('/forecast/staffing'), staleTime: Infinity })
