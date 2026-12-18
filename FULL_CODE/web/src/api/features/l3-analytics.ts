/** F19 natural-language analytics (L3): a question → one of 12 fixed templates; numbers come from the data. */
import { useMutation } from '@tanstack/react-query'
import { post } from '@/api/client'
import type { Source } from '@/api/features/l3-ops'

export const TEMPLATES = [
  'arrivals_by_hour', 'busiest_hour', 'level_mix', 'department_load', 'emergencies', 'median_wait',
  'trend', 'abstain_rate', 'top_flags', 'compare_days', 'alert_stats', 'overload_episodes',
] as const
export type Template = (typeof TEMPLATES)[number]

export interface AskParams {
  template: Template
  date: string | null
  date2: string | null
  start: string | null
  end: string | null
  policy: 'fcfs' | 'nexus' | null
  series: string | null
}

export type Cell = string | number | null

export interface Answer {
  question: string
  params: AskParams
  /** 'keywords' or 'llm:<provider>': who picked the template. Never who wrote the numbers. */
  mapped_by: string
  read_as: string
  read_as_vars: Record<string, string>
  sentence: string
  /** f.analytics.answer.<template>[.none] */
  sentence_key: string
  sentence_vars: Record<string, string>
  table: { columns: string[]; rows: Cell[][] }
  chart: { kind: 'bar' | 'line'; x: string; y: string } | null
  sources: Source[]
  simulated: boolean
}

export const MAX_QUESTION = 300

export const useAsk = () => useMutation({ mutationFn: (question: string) => post<Answer>('/analytics/ask', { question }) })
