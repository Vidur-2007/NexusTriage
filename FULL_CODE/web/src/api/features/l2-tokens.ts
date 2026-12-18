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
  rotate_languages_s: number
  announce: boolean
  updated_at: string
}

export interface CallNextResponse {
  item: QueueItem
  token: number
  room: string
}

export const DISPLAY_POLL_MS = 5_000
export const displayKey = ['l2', 'display'] as const

export const useDisplay = () =>
  useQuery({
    queryKey: displayKey,
    queryFn: () => get<DisplayPayload>('/display'),
    refetchInterval: DISPLAY_POLL_MS,
    refetchIntervalInBackground: true,
  })

export function useCallNext() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { room: string; role: string }) => post<CallNextResponse>('/tokens/call-next', body),
    onSuccess: () => qc.invalidateQueries({ queryKey: displayKey }),
  })
}

export function useMarkSeen() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ visitId, role }: { visitId: string; role: string }) =>
      post<QueueItem>(`/tokens/${encodeURIComponent(visitId)}/seen`, { role }),
    onSuccess: () => qc.invalidateQueries({ queryKey: displayKey }),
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
  return m ? tr(lang, 'f.l2-tokens.room', { n: m[1] ?? '' }) : room
}
