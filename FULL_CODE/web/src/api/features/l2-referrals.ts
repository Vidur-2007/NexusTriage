/** F32 internal referral board (L2): types and hooks for /api/referrals. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from '../client'

export type ReferralStatus = 'sent' | 'acknowledged' | 'completed' | 'rejected'

export interface BoardConfig {
  departments: string[]
  urgencies: string[]
  checklist: string[]
  ack_warn_min: number
  /** The receiving department is a teammate clicking in the demo. */
  simulated: boolean
}

export interface Referral {
  id: number
  visit_id: string
  token: number | null
  from_department: string
  to_department: string
  urgency: string
  reason: string
  note: string
  status: ReferralStatus
  created_at: string
  updated_at: string
  age_min: number
  ack_overdue: boolean
  checklist: Record<string, boolean>
  history: { status: string; at: string; role: string; reason: string }[]
  simulated: boolean
}

export interface Prefill {
  note: string
  source: 'handover' | 'triage'
}

export const referralKeys = {
  board: ['l2', 'referrals', 'board'] as const,
  list: ['l2', 'referrals', 'list'] as const,
}

export const useBoard = () => useQuery({ queryKey: referralKeys.board, queryFn: () => get<BoardConfig>('/referrals/board'), staleTime: 10 * 60_000 })

export const useReferrals = () =>
  useQuery({ queryKey: referralKeys.list, queryFn: () => get<Referral[]>('/referrals'), refetchInterval: 30_000 })

/** The note to start from: handover lines (or the stored triage) and "Reason for referral: ". */
export const fetchPrefill = (visitId: string) => get<Prefill>(`/referrals/prefill/${encodeURIComponent(visitId)}`)

/** The prefill without its trailing "Reason for referral:" line (the dialog adds the typed reason). */
export function prefillBody(note: string): string {
  return note.replace(/\n?Reason for referral:.*$/s, '').trim()
}

export function useCreateReferral() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { visit_id: string; to_department: string; urgency: string; reason: string; note: string; role: string }) =>
      post<Referral>('/referrals', body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: referralKeys.list }),
  })
}

export function useReferralStatus() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: { id: number; status: ReferralStatus; reason?: string; checklist?: Record<string, boolean>; role: string }) =>
      post<Referral>(`/referrals/${id}/status`, body),
    onSettled: () => void qc.invalidateQueries({ queryKey: referralKeys.list }),
  })
}
