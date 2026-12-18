/** F3 emergency board and case timeline (backend nexus/api/emergency.py). Owner: L1. */
import { useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'

export type TimelineKind =
  | 'arrived' | 'triaged' | 'retriaged' | 'alert_raised' | 'alert_acked' | 'alert_escalated' | 'alert_closed'
  | 'accept' | 'escalate' | 'override' | 'remeasure' | 'called' | 'seen'

export interface TimelineEvent {
  /** Queue-clock time (the replayed day's time during a replay). */
  ts: string
  kind: TimelineKind
  label: string
  minutes_from_arrival: number
  /** Made up by the simulated responder during a replay. */
  simulated: boolean
  actor: string
}

/** Real FCFS start (data pack) against the simulated Nexus start for the same visit. */
export interface FcfsComparison {
  visit_id: string
  opd_date: string
  arrival_ts: string
  fcfs_start: string
  fcfs_wait_min: number
  nexus_start_simulated: string
  nexus_wait_min_simulated: number
  /** Negative: seen later than FCFS. */
  minutes_saved: number
  nexus_level_simulated: string
  doctors: number
  simulated: string[]
  source: string
}

export interface CaseTimeline {
  visit_id: string
  arrival_ts: string | null
  level: string
  triaged_level: string
  department: string
  status: string
  events: TimelineEvent[]
  comparison: FcfsComparison | null
  comparison_note: string
}

export interface BoardCase {
  visit_id: string
  level: string
  triaged_level: string
  department: string
  red_flags: string[]
  arrival_ts: string
  status: string
  waited_min: number
  called_at: string | null
  seen_at: string | null
  alert_status: '' | 'open' | 'escalated' | 'acked' | 'closed'
  alert_simulated: boolean
}

export interface EmergencyBoard {
  date: string
  now: string
  levels: string[]
  cases: BoardCase[]
}

export const emergencyKeys = {
  all: ['emergency'] as const,
  board: (date?: string) => ['emergency', 'board', date ?? 'today'] as const,
  timeline: (visitId: string) => ['emergency', 'timeline', visitId] as const,
}

/** The day's board (default: the queue clock's day, i.e. the replayed day during a replay). Waits tick every 15 s. */
export function useEmergencyBoard(date?: string) {
  return useQuery({
    queryKey: emergencyKeys.board(date),
    queryFn: () => get<EmergencyBoard>(`/emergency/cases${date ? `?date=${date}` : ''}`),
    refetchInterval: 15_000,
  })
}

export function useCaseTimeline(visitId: string | undefined) {
  return useQuery({
    queryKey: emergencyKeys.timeline(visitId ?? ''),
    queryFn: () => get<CaseTimeline>(`/emergency/${encodeURIComponent(visitId ?? '')}/timeline`),
    enabled: Boolean(visitId),
    retry: false,
  })
}

/** "/emergencies?visit=OPD-…": the Journey link target (works for any visit, not only emergencies). */
export const journeyHref = (visitId: string) => `/emergencies?visit=${encodeURIComponent(visitId)}`

/** "10:23:09" from a naive ISO time (queue times are already local). */
export const clockTime = (iso: string) => iso.replace('T', ' ').slice(11, 19)
