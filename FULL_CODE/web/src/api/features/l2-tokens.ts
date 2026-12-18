/** F6 tokens, call next and the waiting-area display (L2): types, hooks and the display's own strings. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueueItem } from '@/api/types'
import messages from '@/i18n/features/l2-tokens.json'
import type { Lang } from '@/store/ui'
import { get, post } from '../client'

export interface NowCalling {
  token: number
  /** Simulated room name from config/features/tokens.yaml. */
  room: string
  called_at: string
}

/** GET /api/display: tokens and rooms only, never a complaint, level or flag. */
export interface DisplayPayload {
  now_calling: NowCalling[]
  next_tokens: number[]
  waiting: number
  typical_wait_min: number | null
  /** F31: tokens called but not present, newest first. */
  missed: number[]
  rotate_languages_s: number
  announce: boolean
  updated_at: string
}

export interface CallNextResponse {
  item: QueueItem
  token: number
  room: string
}

export interface TokenInfo {
  visit_id: string
  token: number
  /** Simulated room name; empty until called. */
  room: string
  called_at: string | null
}

export interface RoomLoad {
  room: string
  busy: boolean
  idle_since: string | null
  consults_last_hour: number
}

export interface TokensResponse {
  rooms: string[]
  tokens: TokenInfo[]
  /** F31: per-room load and the suggested room for the next call. */
  loads: RoomLoad[]
  suggested_room: string | null
}

export interface MissResult {
  visit_id: string
  token: number
  missed_count: number
  max_missed: number
  /** This miss ended the visit (seen, "left without being seen"). */
  left: boolean
  recall_after_min: number
}

export const DISPLAY_POLL_MS = 5_000
export const displayKey = ['l2', 'display'] as const
export const tokensKey = ['l2', 'tokens'] as const

export const useTokens = () =>
  useQuery({ queryKey: tokensKey, queryFn: () => get<TokensResponse>('/tokens'), refetchInterval: 15_000, staleTime: 2_000 })

export function useTokenFor(visitId: string): TokenInfo | undefined {
  const { data } = useTokens()
  return data?.tokens.find((t) => t.visit_id === visitId)
}

export const useDisplay = () =>
  useQuery({
    queryKey: displayKey,
    queryFn: () => get<DisplayPayload>('/display'),
    refetchInterval: DISPLAY_POLL_MS,
    refetchIntervalInBackground: true,
  })

function refreshAfterCall(qc: ReturnType<typeof useQueryClient>) {
  for (const key of [displayKey, tokensKey, ['queue'], ['l2', 'waits'], ['l2', 'reassess'], ['l2', 'doctor']])
    void qc.invalidateQueries({ queryKey: key })
}

export function useCallNext() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { room: string; role: string }) => post<CallNextResponse>('/tokens/call-next', body),
    onSuccess: () => refreshAfterCall(qc),
  })
}

export function useMarkSeen() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ visitId, role }: { visitId: string; role: string }) =>
      post<QueueItem>(`/tokens/${encodeURIComponent(visitId)}/seen`, { role }),
    onSuccess: () => refreshAfterCall(qc),
  })
}

/** F31: a called patient did not come. */
export function useNotPresent() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ visitId, role }: { visitId: string; role: string }) =>
      post<MissResult>(`/tokens/${encodeURIComponent(visitId)}/not-present`, { role }),
    onSuccess: () => refreshAfterCall(qc),
  })
}

/** F31: move a called patient to another room (audited). */
export function useMoveRoom() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ visitId, room, role }: { visitId: string; room: string; role: string }) =>
      post<TokenInfo>(`/tokens/${encodeURIComponent(visitId)}/move`, { room, role }),
    onSuccess: () => refreshAfterCall(qc),
  })
}

export type TokensKey = keyof (typeof messages)['en']
export const DISPLAY_LANGS: readonly Lang[] = ['en', 'te', 'hi']

/** The display shows every language in turn, whatever the staff UI language is, so it reads its own strings. */
export function tr(lang: Lang, key: TokensKey, vars: Record<string, string | number> = {}): string {
  const text = (messages[lang] as Partial<Record<TokensKey, string>>)[key] ?? messages.en[key]
  return text.replace(/\{(\w+)\}/g, (m, name: string) => (name in vars ? String(vars[name]) : m))
}

/** "Room 2" in the given language; any other configured name is shown as written. */
export function roomLabel(lang: Lang, room: string): string {
  const m = /^Room (\d+)$/.exec(room)
  return m ? tr(lang, 'f.tokens.room', { n: m[1] ?? '' }) : room
}
