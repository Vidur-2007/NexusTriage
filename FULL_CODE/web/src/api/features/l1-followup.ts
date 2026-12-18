/** F13 adaptive follow-up questions (backend nexus/api/followup.py). Owner: L1. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { post } from '@/api/client'
import type { IntakeRecord, TriageRequest, TriageResult } from '@/api/types'
import type { Lang } from '@/store/ui'

export type Localised = Record<Lang, string>

export interface FollowupOption {
  id: string
  label: Localised
  /** "None of these" / "Not sure": changes nothing. */
  none: boolean
  append: string | null
  set: Record<string, unknown>
}

export interface FollowupQuestion {
  id: string
  text: Localised
  /** A checklist: several options may be ticked. */
  multi: boolean
  options: FollowupOption[]
}

export interface QuestionSet {
  visit_id: string
  questions: FollowupQuestion[]
}

/** Question id -> ticked option ids. */
export type Answers = Record<string, string[]>

export interface FollowupPreview {
  visit_id: string
  before: TriageResult
  after: TriageResult
  /** Level, department or red flags differ. */
  changed: boolean
  /** e.g. "Level 3 → Level 2: RF_DENGUE_WARNING" */
  summary: string
  new_flags: string[]
  /** The queue keeps this more urgent current level if the update is used. */
  kept_level: string | null
  /** The updated form, ready for POST /api/triage. */
  record: IntakeRecord
}

export function useFollowupQuestions(visitId: string | undefined) {
  return useQuery({
    queryKey: ['followup', visitId ?? ''],
    queryFn: () => post<QuestionSet>('/followup/questions', { visit_id: visitId }),
    enabled: Boolean(visitId),
    retry: false,
  })
}

export const useFollowupPreview = () =>
  useMutation({ mutationFn: (body: { visit_id: string; answers: Answers }) => post<FollowupPreview>('/followup/preview', body) })

/** "Use updated triage": a normal re-triage of the same visit, sent as source "followup" (audited). */
export function useApplyFollowup() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (record: IntakeRecord) => post<TriageResult>('/triage', { ...record, source: 'followup' } satisfies TriageRequest),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['queue'] })
      void qc.invalidateQueries({ queryKey: ['audit'] })
      void qc.invalidateQueries({ queryKey: ['followup'] })
    },
  })
}

/** The console replaces its result card with the re-triaged one (pages/Console.tsx listens). */
export const RESULT_REPLACED_EVENT = 'nexus:result-replaced'

export interface ResultReplaced {
  result: TriageResult
  record: IntakeRecord
}

export function replaceResult(detail: ResultReplaced): void {
  window.dispatchEvent(new CustomEvent<ResultReplaced>(RESULT_REPLACED_EVENT, { detail }))
}

/** Tick or untick an option: "None of these" clears the others; a single-choice question keeps one. */
export function toggle(question: FollowupQuestion, ticked: string[], optionId: string): string[] {
  const option = question.options.find((o) => o.id === optionId)
  if (!option) return ticked
  if (ticked.includes(optionId)) return ticked.filter((id) => id !== optionId)
  if (!question.multi || option.none) return [optionId]
  const none = new Set(question.options.filter((o) => o.none).map((o) => o.id))
  return [...ticked.filter((id) => !none.has(id)), optionId]
}
