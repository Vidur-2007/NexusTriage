/** F24 model monitoring and F15 staff-vs-AI disagreement (L3). */
import { useMutation, useQuery } from '@tanstack/react-query'
import { get, post } from '@/api/client'

export type MonitorStatus = 'ok' | 'watch' | 'drift' | 'too_few'

export interface MonitorStat {
  key: string
  label: string
  reference: Record<string, number>
  live: Record<string, number>
  psi: number | null
  status: MonitorStatus
  line: string | null
  top_category: string | null
}

export interface MonitorResponse {
  reference_label: string
  reference_n: number
  live_label: string
  live_n: number
  abstain: { reference: number; live: number; band: number; status: MonitorStatus }
  overall: MonitorStatus
  stats: MonitorStat[]
  thresholds: Record<string, number>
}

export interface Disagreement {
  visit_id: string
  suggested: string
  final: string
  action: string
  role: string
  reason: string
  at: string
  direction: 'up' | 'down'
}

export interface DisagreementResponse {
  date: string | null
  visits: number
  accepted: number
  agreed: number
  agreement_rate: number | null
  matrix: Record<string, Record<string, number>>
  by_role: Array<{ role: string; visits: number; agreed: number; rate: number | null }>
  top_reasons: Array<{ text: string; count: number }>
  disagreements: Disagreement[]
  simulated: boolean
}

export const useMonitor = () => useQuery({ queryKey: ['monitor'], queryFn: () => get<MonitorResponse>('/monitor'), refetchInterval: 30_000, retry: false })

export const useMonitorFile = () =>
  useMutation({
    mutationFn: (file: File) => {
      const form = new FormData()
      form.append('file', file, file.name)
      return post<MonitorResponse>('/monitor/file', form)
    },
  })

export const useDisagreement = () =>
  useQuery({ queryKey: ['monitor-disagreement'], queryFn: () => get<DisagreementResponse>('/monitor/disagreement'), refetchInterval: 30_000, retry: false })
