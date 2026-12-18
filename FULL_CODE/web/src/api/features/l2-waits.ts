/** F4 predicted wait and F5 re-check reminders (L2): types and hooks for /api/waits and /api/reassess. */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef } from 'react'
import { useFeed } from '@/api/feed'
import type { MessageKey, Vars } from '@/i18n'
import { get } from '../client'

export interface WaitEstimate {
  visit_id: string
  /** 1 = next to be seen. */
  position: number
  /** Patients ahead, counted by level ("1".."5", "ABSTAIN"). */
  ahead: Record<string, number>
  minutes_p10: number
  minutes_p50: number
  minutes_p90: number
  assumes: string
}

export interface BacktestSummary {
  /** Always "simulated day". */
  label: string
  dates: string[]
  mae_by_level: Record<string, number>
  coverage_by_level: Record<string, number>
}

export interface WaitsResponse {
  queue_time: string
  enabled: boolean
  average_p50_min: number | null
  estimates: WaitEstimate[]
  assumes: string
  backtest: BacktestSummary | null
}

export type DueKind = 'first' | 'repeat' | 'courtesy'

export interface DueRecheck {
  visit_id: string
  level: string
  waited_min: number
  due_since_min: number
  kind: DueKind
  interval_min: number
  reason: string
  unattended: boolean
}

export interface ReassessResponse {
  queue_time: string
  due: DueRecheck[]
  unattended: number
}

export const l2Keys = {
  waits: ['l2', 'waits'] as const,
  reassess: ['l2', 'reassess'] as const,
  tokens: ['l2', 'tokens'] as const,
  display: ['l2', 'display'] as const,
  doctor: ['l2', 'doctor'] as const,
}

const POLL_MS = 15_000

export const useWaits = () =>
  useQuery({ queryKey: l2Keys.waits, queryFn: () => get<WaitsResponse>('/waits'), refetchInterval: POLL_MS, staleTime: 2_000 })

export const useReassess = () =>
  useQuery({ queryKey: l2Keys.reassess, queryFn: () => get<ReassessResponse>('/reassess'), refetchInterval: POLL_MS, staleTime: 2_000 })

/** The estimate of one visit from the shared /api/waits query (one request for every row). */
export function useWaitFor(visitId: string): WaitEstimate | undefined {
  const { data } = useWaits()
  return data?.estimates.find((e) => e.visit_id === visitId)
}

export function useDueFor(visitId: string): DueRecheck | undefined {
  const { data } = useReassess()
  return data?.due.find((d) => d.visit_id === visitId)
}

/**
 * Keeps the L2 queries fresh from the feed: queue changes and token events refetch waits, re-checks,
 * tokens and the display, at most once a second (a 60x replay sends many upserts).
 */
export function useL2Live(): void {
  const qc = useQueryClient()
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  useFeed(
    () => {
      if (timer.current) return
      timer.current = setTimeout(() => {
        timer.current = undefined
        for (const key of Object.values(l2Keys)) void qc.invalidateQueries({ queryKey: key })
      }, 1000)
    },
    ['upsert', 'remove', 'tokens.*', 'doctor.*'],
  )
}

/** "~12 min" style label for a p50 in minutes. */
export function fmtMinutes(min: number): string {
  if (min < 1) return '<1 min'
  if (min < 60) return `${Math.round(min)} min`
  return `${Math.floor(min / 60)} h ${String(Math.round(min % 60)).padStart(2, '0')}`
}

/** The due reason in the UI language (the API's English `reason` is for the audit and logs). */
export function dueText(t: (k: MessageKey, v?: Vars) => string, d: DueRecheck): string {
  const vars = { waited: Math.round(d.waited_min), level: d.level, interval: Math.round(d.interval_min) }
  if (d.kind === 'courtesy') return t('f.reassess.courtesy', vars)
  if (d.kind === 'repeat') return t('f.reassess.repeat', vars)
  return t(d.level === 'ABSTAIN' ? 'f.reassess.firstAbstain' : 'f.reassess.first', vars)
}
