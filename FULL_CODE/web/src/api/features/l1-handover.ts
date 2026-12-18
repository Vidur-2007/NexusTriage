/** F2 doctor handover summary (backend nexus/api/handover.py). Owner: L1. The doctor view (L2 F17) reuses `useHandover`. */
import { useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'

export interface Handover {
  visit_id: string
  /** Seven lines, in the order the doctor hears them. */
  lines: string[]
  /** The lines joined with newlines (what Copy puts on the clipboard). */
  text: string
  generated_at: string
}

export const handoverKey = (visitId: string) => ['handover', visitId] as const

/** The visit's handover; disabled without an id. A visit not triaged through the queue is a 404 (no retry). */
export function useHandover(visitId: string | undefined) {
  return useQuery({
    queryKey: handoverKey(visitId ?? ''),
    queryFn: () => get<Handover>(`/queue/${encodeURIComponent(visitId ?? '')}/handover`),
    enabled: Boolean(visitId),
    retry: false,
  })
}
