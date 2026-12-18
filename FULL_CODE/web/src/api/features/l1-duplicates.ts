/** F22 duplicate-registration detection (backend nexus/api/duplicates.py). Owner: L1. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from '@/api/client'
import { keys } from '@/api/hooks'
import type { Role, TriageRequest, TriageResult } from '@/api/types'

export type DuplicateStatus = 'open' | 'same_patient' | 'different'
export type DuplicateDecision = 'same_patient' | 'different'

export interface Duplicate {
  id: number
  /** The later registration. */
  visit_id: string
  /** The earlier registration it looks like. */
  other_id: string
  /** Complaint similarity 0–1. */
  score: number
  reasons: string[]
  minutes_apart: number
  status: DuplicateStatus
  created_at: string
  decided_at: string | null
  decided_role: string
  /** "Same patient": the visit left in the queue. */
  kept: string | null
  /** The pack has no patient identity: a suggestion only. */
  heuristic: boolean
}

export const duplicateKeys = { all: ['duplicates'] as const, open: ['duplicates', 'open'] as const }

export function useOpenDuplicates() {
  return useQuery({ queryKey: duplicateKeys.open, queryFn: () => get<Duplicate[]>('/duplicates?status=open'), retry: false })
}

export function useDecideDuplicate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, decision, role }: { id: number; decision: DuplicateDecision; role: Role }) =>
      post<Duplicate>(`/duplicates/${id}`, { decision, role }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: duplicateKeys.all })
      void qc.invalidateQueries({ queryKey: keys.queue })
      void qc.invalidateQueries({ queryKey: ['audit'] })
    },
  })
}

/** The open suspicion a queue row belongs to (either side of the pair), and the other visit's id. */
export function duplicateFor(visitId: string, open: Duplicate[] | undefined): { dup: Duplicate; other: string } | null {
  const dup = open?.find((d) => d.visit_id === visitId || d.other_id === visitId)
  return dup ? { dup, other: dup.visit_id === visitId ? dup.other_id : dup.visit_id } : null
}

const VOWELS = /[aeiou]/

/**
 * Small spelling changes a second registration desk might make: the first long word gets a doubled or
 * dropped vowel, the second has two inner letters swapped, and the punctuation goes. Deterministic.
 */
export function respell(text: string): string {
  let n = 0
  const words = text.replace(/[,.;!?]+/g, ' ').split(/\s+/).filter(Boolean)
  const out = words.map((w) => {
    if (w.length < 4 || !/^[a-z]+$/i.test(w) || n >= 2) return w
    n += 1
    if (n === 1) {
      const i = w.slice(1).search(VOWELS) + 1
      return i > 0 ? w.slice(0, i) + w[i] + w.slice(i) : w
    }
    return w.slice(0, 1) + w[2] + w[1] + w.slice(3)
  })
  return out.join(' ')
}

/** The same patient registered again a few minutes later at another desk (simulated): a new visit id. */
export function duplicateOf(last: TriageRequest): TriageRequest {
  const copy: TriageRequest = { ...last, chief_complaint: respell(last.chief_complaint ?? ''), source: 'console' }
  delete copy.visit_id
  delete copy.arrival_ts
  return copy
}

export function useInjectDuplicate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (last: TriageRequest) => post<TriageResult>('/triage', duplicateOf(last)),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: keys.queue })
      void qc.invalidateQueries({ queryKey: duplicateKeys.all })
    },
  })
}
