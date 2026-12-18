/** F20 trends with a spike alert and F21 briefing link (L3). */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { apiUrl, get } from '@/api/client'

export interface TrendPoint {
  date: string
  arrivals: number
  count: number
  /** Synthetic visits added by "Simulate outbreak" (not pack data). */
  synthetic: number
  rate: number
  baseline: number | null
  threshold: number | null
  reduced_session: boolean
  spike: boolean
}

export interface TrendSeries { key: string; rule: string; points: TrendPoint[]; spike_days: string[] }

export interface TrendsResponse {
  start: string
  end: string
  spike_rule: string
  simulated: boolean
  simulated_series: string | null
  any_spike: boolean
  series: TrendSeries[]
  source: string
}

export const useTrends = (simulate: boolean) =>
  useQuery({
    queryKey: ['trends', simulate],
    queryFn: () => get<TrendsResponse>(`/trends${simulate ? '?simulate_outbreak=true' : ''}`),
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  })

export const briefingUrl = (date: string) => apiUrl(`/briefing?date=${date}`)
