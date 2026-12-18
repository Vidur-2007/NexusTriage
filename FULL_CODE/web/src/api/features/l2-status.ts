/** F30 patient status page (L2): types, hooks, the public URL for QR codes, and the page's own strings. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import messages from '@/i18n/features/l2-status.json'
import type { Lang } from '@/store/ui'
import { get, post } from '../client'
import type { NowCalling } from './l2-tokens'
import type { DelayReason } from './l2-waits'

export interface Direction {
  room: string
  floor: number
  en: string
  te: string
  hi: string
}

/** GET /api/status/{token}: non-clinical fields only. */
export interface PatientStatus {
  token: number
  date: string
  state: 'waiting' | 'called' | 'missed' | 'seen' | 'left'
  people_ahead: number | null
  wait: { p10: number; p50: number; p90: number } | null
  room: string
  missed_count: number
  now_calling: NowCalling[]
  department: string | null
  directions: Direction | null
  feedback_open: boolean
  /** F34: why the wait (counts only). */
  delay_reasons: DelayReason[]
  poll_s: number
  updated_at: string
}

export interface FeedbackIn {
  wait: 1 | 2 | 3
  staff: 1 | 2 | 3
  clear: 1 | 2 | 3
  comment: string
  complaint: boolean
  lang: Lang
}

const q = (date?: string) => (date ? `?date=${encodeURIComponent(date)}` : '')

export const statusKey = (token: number, date?: string) => ['l2', 'status', token, date ?? ''] as const

export const usePatientStatus = (token: number | null, date?: string) =>
  useQuery({
    queryKey: statusKey(token ?? 0, date),
    queryFn: () => get<PatientStatus>(`/status/${token}${q(date)}`),
    enabled: token !== null,
    retry: false,
    refetchInterval: (query) => (query.state.data?.poll_s ?? 10) * 1000,
    refetchIntervalInBackground: false,
  })

export function useSendFeedback(token: number, date?: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: FeedbackIn) => post<{ id: number }>(`/status/${token}/feedback${q(date)}`, body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['l2', 'status', token] }),
  })
}

/** Base URL patients' phones can reach: VITE_PUBLIC_URL (the laptop's LAN address in the demo), else this origin. */
export function publicBase(): string {
  const env = (import.meta.env.VITE_PUBLIC_URL as string | undefined)?.trim()
  return (env || window.location.origin).replace(/\/+$/, '')
}

/** `/status/<token>` (or `/status/find` for the token entry form) on the public base. */
export function statusUrl(token: number | 'find'): string {
  return `${publicBase()}/status/${token}`
}

export type StatusKey = keyof (typeof messages)['en']

/** The status page's strings in the patient's chosen language (independent of the staff UI language). */
export function str(lang: Lang, key: StatusKey, vars: Record<string, string | number> = {}): string {
  const text = (messages[lang] as Partial<Record<StatusKey, string>>)[key] ?? messages.en[key]
  return text.replace(/\{(\w+)\}/g, (m, name: string) => (name in vars ? String(vars[name]) : m))
}
