/** F1 emergency alerts: types and hooks (backend nexus/api/alerts.py). Owner: L1. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from '@/api/client'
import type { Role } from '@/api/types'

export type AlertSeverity = 'critical' | 'high' | 'nurse'
export type AlertStatus = 'open' | 'escalated' | 'acked' | 'closed'

export interface Alert {
  id: number
  visit_id: string
  level: string
  severity: AlertSeverity
  status: AlertStatus
  raised_at: string
  deadline: string
  timeout_s: number
  escalate_to: string
  acked_at: string | null
  acked_role: string
  ack_s: number | null
  escalated_at: string | null
  simulated: boolean
  red_flags: string[]
  department: string
}

export interface AlertView extends Alert {
  /** Queue-clock seconds until escalation (open alerts only). */
  remaining_s: number | null
}

export interface AlertList {
  now: string
  alerts: AlertView[]
}

export interface AlertStatBlock {
  n: number
  n_acked: number
  n_escalated: number
  ack_median_s: number | null
  ack_p90_s: number | null
}

export interface AlertStats extends AlertStatBlock {
  by_severity: Record<string, AlertStatBlock>
  simulated_share: number
  real: AlertStatBlock
  simulated: AlertStatBlock
}

export const alertKeys = {
  all: ['alerts'] as const,
  list: (status: 'open' | 'all', visitId?: string) => ['alerts', status, visitId ?? ''] as const,
  stats: ['alerts', 'stats'] as const,
}

/**
 * Alerts from the server. While any alert is open it refreshes every second: the countdown is the
 * server's queue clock (a 60x replay counts down 60 s per second), so the browser never guesses the speed.
 */
export function useAlerts(status: 'open' | 'all' = 'open', visitId?: string) {
  const qs = new URLSearchParams({ status, ...(visitId ? { visit_id: visitId } : {}) })
  return useQuery({
    queryKey: alertKeys.list(status, visitId),
    queryFn: () => get<AlertList>(`/alerts?${qs.toString()}`),
    refetchInterval: (q) => (q.state.data?.alerts.some((a) => a.status === 'open') ? 1000 : false),
  })
}

export function useAckAlert() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, role }: { id: number; role: Role }) => post<Alert>(`/alerts/${id}/ack`, { role }),
    onSettled: () => void qc.invalidateQueries({ queryKey: alertKeys.all }),
  })
}

export const useAlertStats = () => useQuery({ queryKey: alertKeys.stats, queryFn: () => get<AlertStats>('/alerts/stats') })

/** "0:18" */
export function fmtCountdown(seconds: number): string {
  const s = Math.max(0, Math.ceil(seconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** Two short tones, no audio file. Silently does nothing where Web Audio is missing or blocked. */
export function beep(): void {
  try {
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!Ctx) return
    const ctx = new Ctx()
    for (const [i, freq] of [880, 660].entries()) {
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.frequency.value = freq
      gain.gain.setValueAtTime(0.15, ctx.currentTime + i * 0.18)
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.18 + 0.15)
      osc.connect(gain).connect(ctx.destination)
      osc.start(ctx.currentTime + i * 0.18)
      osc.stop(ctx.currentTime + i * 0.18 + 0.16)
    }
    setTimeout(() => void ctx.close(), 600)
  } catch {
    /* no sound is fine */
  }
}
