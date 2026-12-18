/** F17 doctor view (L2): types and hooks for /api/doctor, plus L1's handover with its fallback. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueueItem, RuleHit, VitalState } from '@/api/types'
import { ApiError, get, post } from '../client'

export interface VitalLine {
  name: string
  value: number | null
  state: VitalState
  note: string
}

export interface ConsultNote {
  id: number
  created_at: string
  role: string
  text: string
}

export interface CurrentPatient {
  item: QueueItem
  token: number
  /** Queue clock time of the call. */
  called_at: string | null
  /** Wall-clock time of the call: consult minutes start here. */
  called_wall: string
  complaint: string
  age: number | null
  sex: string
  /** The stored triage result's reasons: the fallback while L1's handover endpoint is not merged. */
  reasons: string[]
  rule_hits: RuleHit[]
  vitals: VitalLine[]
  notes: ConsultNote[]
}

export interface DoctorCurrentResponse {
  room: string
  /** Simulated roster name (config/features/doctor.yaml). */
  doctor: string
  patient: CurrentPatient | null
}

export interface ConsultEntry {
  visit_id: string
  token: number
  level: string
  called_wall: string
  seen_wall: string | null
  /** Call -> seen on the wall clock (real clicks); null while open. */
  minutes: number | null
  status: 'open' | 'done' | 'missed'
}

export interface DoctorTodayResponse {
  room: string
  doctor: string
  consults: ConsultEntry[]
  median_minutes: number | null
}

/** L1 F2 `GET /api/queue/{id}/handover`. */
export interface Handover {
  text: string
  lines: string[]
  generated_at: string
}

export const doctorKeys = {
  current: (room: string) => ['l2', 'doctor', 'current', room] as const,
  today: (room: string) => ['l2', 'doctor', 'today', room] as const,
  /** Outside ['l2', 'doctor'] so live queue events do not re-ask L1's endpoint every second. */
  handover: (visitId: string) => ['l2', 'handover', visitId] as const,
}

const room$ = (room: string) => encodeURIComponent(room)

export const useDoctorCurrent = (room: string) =>
  useQuery({
    queryKey: doctorKeys.current(room),
    queryFn: () => get<DoctorCurrentResponse>(`/doctor/${room$(room)}/current`),
    enabled: !!room,
    refetchInterval: 10_000,
  })

export const useDoctorToday = (room: string) =>
  useQuery({
    queryKey: doctorKeys.today(room),
    queryFn: () => get<DoctorTodayResponse>(`/doctor/${room$(room)}/today`),
    enabled: !!room,
    refetchInterval: 30_000,
  })

/** L1's handover summary; `null` when that endpoint is not there yet (404), so the page shows the reasons. */
export const useHandover = (visitId: string | undefined) =>
  useQuery({
    queryKey: doctorKeys.handover(visitId ?? ''),
    queryFn: async () => {
      try {
        return await get<Handover>(`/queue/${encodeURIComponent(visitId ?? '')}/handover`)
      } catch (e) {
        if (e instanceof ApiError && (e.status === 404 || e.status === 405)) return null
        throw e
      }
    },
    enabled: !!visitId,
    retry: false,
    staleTime: 30_000,
  })

export function useSaveNote() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ visitId, text }: { visitId: string; text: string }) =>
      post<ConsultNote>(`/doctor/${encodeURIComponent(visitId)}/note`, { text, role: 'doctor' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['l2', 'doctor'] }),
  })
}

/** Consult length: "40 s" under a minute, else "3.4 min". */
export function fmtConsult(minutes: number): string {
  return minutes < 1 ? `${Math.round(minutes * 60)} s` : `${minutes.toFixed(1)} min`
}

/** "12:04" from an ISO time (local wall clock). */
export function hhmm(iso: string | null | undefined): string {
  return iso ? iso.slice(11, 16) : '–'
}
