/** F8 OPD operations dashboard (L3): types and hooks for /api/ops/day and /api/ops/overview. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'

/** Where a number comes from: the pack's files, our pipeline's triage, the queue simulator, or the live queue. */
export type Source = 'pack' | 'pipeline' | 'simulation' | 'queue'

export interface Count { key: string; count: number; share: number }
export interface Counts { source: Source; total: number; items: Count[] }
export interface Total { source: Source; value: number }
export interface PolicyPair { fcfs: number; nexus: number }

export interface OpsDay {
  date: string
  weekday: string
  split: 'train' | 'holdout' | 'test' | string
  session: string | null
  arrivals: Total
  emergencies: Total
  abstains: Total
  arrivals_by_hour: { source: Source; items: Array<{ hour: number; count: number }> }
  peak_hour: { source: Source; hour: number | null; count: number }
  level_mix: Counts
  department_load: Counts
  top_flags: Counts
  language_mix: Counts
  age_bands: Counts
  arrival_modes: Counts
  fcfs_vs_nexus: { source: Source; doctors: number; emergency_median: PolicyPair; all_p90: PolicyPair } | null
}

export interface DayTotal { date: string; weekday: string; split: string; session: string | null; arrivals: number; emergencies: number; abstains: number }

export interface OpsOverview {
  days: DayTotal[]
  weekday_averages: Array<{ weekday: string; days: number; mean_arrivals: number }>
  heatmap: Array<{ weekday: string; hour: number; mean_arrivals: number }>
  sources: Record<string, Source>
}

export const useOpsDay = (date: string) =>
  useQuery({ queryKey: ['ops-day', date], queryFn: () => get<OpsDay>(`/ops/day?date=${date}`), staleTime: Infinity, placeholderData: keepPreviousData })

export const useOpsOverview = () => useQuery({ queryKey: ['ops-overview'], queryFn: () => get<OpsOverview>('/ops/overview'), staleTime: Infinity })
