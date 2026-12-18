/** F38 patient-safety board and incidents (L3). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from '@/api/client'
import { useFeed } from '@/api/feed'

export interface Metric { key: string; value: number | string | null; unit: string }
export interface RuleRate { rule_id: string; day: number; day_per_100: number; holdout_per_100: number | null }
export type SectionKey = 'alerts' | 'first_assessment' | 'overdue' | 'unattended' | 'recheck' | 'tokens' | 'rule_hits'
export interface Section { key: SectionKey; source: string; available: boolean; reason: string; metrics: Metric[]; rules: RuleRate[]; simulated: boolean }
export interface SafetyBoard { date: string; now: string; sections: Section[] }

export interface Incident {
  id: number
  created_at: string
  type: string
  severity: string
  description: string
  visit_id: string | null
  reporter: string
  status: string
  review_note: string
  reviewed_by: string
  reviewed_at: string | null
}
export interface IncidentList {
  items: Incident[]
  trend: { date: string; total: number; by_severity: Record<string, number> }[]
  by_type: Record<string, number>
  by_status: Record<string, number>
  types: string[]
  severities: string[]
  statuses: string[]
}
export interface IncidentInput { type: string; severity: string; description: string; visit_id: string | null; anonymous: boolean; role: 'nurse' | 'doctor' }

export const BOARD_POLL_MS = 30_000

export function useSafetyBoard(date: string | null) {
  const qc = useQueryClient()
  useFeed(() => void qc.invalidateQueries({ queryKey: ['safetyboard'] }), ['upsert', 'remove', 'alerts.*'])
  return useQuery({ queryKey: ['safetyboard', date], queryFn: () => get<SafetyBoard>(`/safetyboard${date ? `?date=${date}` : ''}`), refetchInterval: BOARD_POLL_MS })
}

export const useIncidents = () => useQuery({ queryKey: ['incidents'], queryFn: () => get<IncidentList>('/incidents') })

export function useReportIncident() {
  const qc = useQueryClient()
  return useMutation({ mutationFn: (body: IncidentInput) => post<Incident>('/incidents', body), onSuccess: () => qc.invalidateQueries({ queryKey: ['incidents'] }) })
}

export function useReviewIncident() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, status, note }: { id: number; status: string; note: string }) => post<Incident>(`/incidents/${id}/review`, { status, note, role: 'doctor' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['incidents'] }),
  })
}
