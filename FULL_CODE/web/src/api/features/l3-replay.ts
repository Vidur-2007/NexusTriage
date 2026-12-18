/** F23 side-by-side replay (L3): one day's FCFS and Nexus timelines with consult end times. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'
import type { SimResult } from '@/api/types'

export interface ReplayRow {
  visit_id: string
  /** Minutes from opd_start (08:00). */
  arrival_min: number
  start_min: number
  end_min: number
  level: string
}

export interface ReplayDay {
  date: string
  fcfs: ReplayRow[]
  nexus: ReplayRow[]
}

interface RawRow { visit_id: string; arrival_min: number; start_min: number; level: string | number; end_min?: number; consult_min?: number }

const rows = (sim: SimResult): ReplayRow[] =>
  (sim.timeline_sample as unknown as RawRow[]).map((r) => ({
    visit_id: r.visit_id,
    arrival_min: r.arrival_min,
    start_min: r.start_min,
    end_min: r.end_min ?? r.start_min + (r.consult_min ?? 0),
    level: String(r.level),
  }))

export const useReplayDay = (date: string, doctors: number) =>
  useQuery({
    queryKey: ['replay-day', date, doctors],
    queryFn: async (): Promise<ReplayDay> => {
      const res = await get<{ date: string; fcfs: SimResult; nexus: SimResult }>(`/simulation?date=${date}&doctors=${doctors}&include_end=true`)
      return { date: res.date, fcfs: rows(res.fcfs), nexus: rows(res.nexus) }
    },
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  })
