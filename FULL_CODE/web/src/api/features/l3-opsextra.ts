/** F45 ops extras and F51 visit search / audit filters (L3): types and hooks. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'
import type { AuditEntry } from '@/api/types'

export interface FlowNode { name: string; stage: 'mode' | 'level' | 'department' }
export interface Flow { date: string; total: number; nodes: FlowNode[]; links: Array<{ source: number; target: number; value: number }>; sources: Record<string, string> }

export interface PeriodSummary {
  period: string; start: string; end: string; days: number; partial: boolean
  arrivals: number; mean_per_day: number; emergencies: number; abstains: number; busiest_day: string; busiest_arrivals: number
}
export interface Summaries { weeks: PeriodSummary[]; months: PeriodSummary[] }

export interface Spread { n: number; median: number | null; p90: number | null }
export interface RoomStat { room: string; called: number; consults: number; median_consult_min: number | null }
export interface MeasuredTimes { date: string; source: 'queue'; available: boolean; reason: string; patients: number; registration_to_call: Spread; call_to_seen: Spread; rooms: RoomStat[] }

export interface VisitHit { visit_id: string; token_no: number | null; level: string; department: string; status: string; arrival_ts: string; complaint: string; matched: Array<'visit' | 'token' | 'complaint'>; href: string }
export interface VisitSearch { date: string; q: string; total: number; hits: VisitHit[] }

export interface AuditFilters { action: string; role: string; visit: string; date: string }
export interface AuditFiltered { n_entries: number; chain_valid: boolean; matched: number; entries: AuditEntry[]; actions: string[]; roles: string[] }

export const TIMES_POLL_MS = 15_000

export const useFlow = (date: string) =>
  useQuery({ queryKey: ['ops-flow', date], queryFn: () => get<Flow>(`/ops/flow?date=${date}`), staleTime: Infinity, placeholderData: keepPreviousData })

export const useSummaries = () => useQuery({ queryKey: ['ops-summaries'], queryFn: () => get<Summaries>('/ops/summaries'), staleTime: Infinity })

export const useMeasuredTimes = () => useQuery({ queryKey: ['ops-times'], queryFn: () => get<MeasuredTimes>('/ops/times'), refetchInterval: TIMES_POLL_MS })

export const useVisitSearch = (q: string) =>
  useQuery({
    queryKey: ['ops-search', q],
    queryFn: () => get<VisitSearch>(`/ops/search?q=${encodeURIComponent(q)}`),
    enabled: q.trim().length > 0,
    placeholderData: keepPreviousData,
  })

/** Minutes east of UTC, so the server matches the date the reader sees. */
export const tzOffsetMin = () => -new Date().getTimezoneOffset()

export const auditQuery = (f: AuditFilters) => {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(f)) if (v) p.set(k, v)
  if (f.date) p.set('tz_offset_min', String(tzOffsetMin()))
  return p.toString()
}

export const useAuditFiltered = (f: AuditFilters) =>
  useQuery({ queryKey: ['ops-audit', f], queryFn: () => get<AuditFiltered>(`/ops/audit?${auditQuery(f)}`), placeholderData: keepPreviousData })
