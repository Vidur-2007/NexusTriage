/** F10 input quality (backend nexus/api/quality.py). Owner: L1. */
import { useQuery } from '@tanstack/react-query'
import { get } from '@/api/client'

export type QualitySeverity = 'info' | 'warn' | 'alert'

export interface QualityItem {
  code: string
  severity: QualitySeverity
  message: string
  penalty: number
  /** Form fields to ring for the nurse to check. */
  fields: string[]
}

export interface Contradiction {
  id: string
  message: string
  fields: string[]
}

export interface QualityReport {
  visit_id: string
  /** 0–100; it never changes the level. */
  score: number
  band: 'good' | 'check' | 'poor'
  items: QualityItem[]
  contradictions: Contradiction[]
  ood: { similarity: number | null; threshold: number; unusual: boolean; note: string }
}

export function useQuality(visitId: string | undefined) {
  return useQuery({
    queryKey: ['quality', visitId ?? ''],
    queryFn: () => get<QualityReport>(`/quality/${encodeURIComponent(visitId ?? '')}`),
    enabled: Boolean(visitId),
    retry: false,
  })
}

/** The result card asks the intake form to ring fields amber (slots/intake/l1-quality-ring.tsx listens). */
export const CHECK_FIELDS_EVENT = 'nexus:quality-check-fields'

export function ringFields(fields: string[]): void {
  window.dispatchEvent(new CustomEvent<string[]>(CHECK_FIELDS_EVENT, { detail: fields }))
}
