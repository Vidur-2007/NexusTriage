/** F40 ambulance pre-alerts (backend api/prealert.py). Owner: L1 (01-LAPTOP-1-SPEC.md F40). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { get, post } from '@/api/client'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import { useFeed } from '@/api/feed'
import { useUi } from '@/store/ui'

export interface PrealertIn {
  eta_min: number
  age_years: number
  sex: 'M' | 'F' | 'Other'
  what: string
  bp_systolic?: number | null
  bp_diastolic?: number | null
  pulse_bpm?: number | null
  temp_c?: number | null
  spo2_pct?: number | null
  simulated: boolean
  role: string
}
export interface Prealert extends Omit<PrealertIn, 'role'> {
  id: number
  status: 'en_route' | 'arrived'
  created_at: string
  eta_at: string
  arrived_at: string | null
}
export interface PrealertList { now: string; prealerts: Prealert[] }

export const prealertKeys = { all: ['prealerts'] as const, list: (status: string) => ['prealerts', status] as const }

export const getPrealert = (id: string | number) => get<Prealert>(`/prealerts/${encodeURIComponent(String(id))}`)

/** Pre-alerts with the server clock offset, so countdowns follow the server's ETA. Live via the feed. */
export function usePrealerts(status: 'en_route' | 'all' = 'en_route') {
  const qc = useQueryClient()
  useFeed(() => void qc.invalidateQueries({ queryKey: prealertKeys.all }), ['prealert.*'])
  return useQuery({
    queryKey: prealertKeys.list(status),
    queryFn: async () => {
      const sent = Date.now()
      const list = await get<PrealertList>(`/prealerts?status=${status}`)
      return { ...list, offsetMs: new Date(list.now).getTime() - (sent + Date.now()) / 2 }
    },
    refetchInterval: 30_000,
  })
}

export function useCreatePrealert() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: PrealertIn) => post<Prealert>('/prealerts', body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: prealertKeys.all }),
  })
}

export function useArrived() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, role }: { id: number; role: string }) => post<Prealert>(`/prealerts/${id}/arrived`, { role }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: prealertKeys.all }),
  })
}

/** "8 min", "45 s", or "due" once the ETA has passed. */
export function etaText(etaAt: string, nowMs: number): { text: string; due: boolean } {
  const s = Math.round((new Date(etaAt).getTime() - nowMs) / 1000)
  if (s <= 0) return { text: '', due: true }
  return { text: s >= 60 ? `${Math.ceil(s / 60)} min` : `${s} s`, due: false }
}

/** "45 M, road accident". */
export const prealertLine = (p: Pick<Prealert, 'age_years' | 'sex' | 'what'>) => `${p.age_years} ${p.sex}, ${p.what}`

/** "Start triage": mark the pre-alert arrived (audited) and open the console with it in the form. */
export function useStartTriage(): { start: (id: number) => void; pending: boolean } {
  const arrived = useArrived()
  const navigate = useNavigate()
  const role = useUi((s) => s.role)
  return {
    start: (id) => arrived.mutate({ id, role }, { onSuccess: () => void navigate(`/console?prealert=${id}`) }),
    pending: arrived.isPending,
  }
}

/** Date.now(), refreshed every `ms` (countdowns). */
export function useNow(ms = 1000): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), ms)
    return () => clearInterval(id)
  }, [ms])
  return now
}
