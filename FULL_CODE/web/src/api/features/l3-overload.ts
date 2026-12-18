/** F9 department load and overload alerts (L3): types, the /api/ops/live poll and the feature's translator. */
import { useQuery } from '@tanstack/react-query'
import { useCallback } from 'react'
import { get } from '@/api/client'
import dict from '@/i18n/features/l3-overload.json'
import { useUi } from '@/store/ui'

export type LoadStatus = 'ok' | 'busy' | 'overloaded'

export interface DepartmentLoad {
  department: string
  in_window: number
  /** Team-chosen capacity for the window: simulated, the pack has none. */
  capacity: number
  load: number
  status: LoadStatus
  waiting: number
  overdue: number
  oldest_wait_min: number | null
  suggestion: string | null
  suggestion_key: string | null
}

export interface LiveLoad {
  now: string
  window_min: number
  capacity_simulated: boolean
  departments: DepartmentLoad[]
}

/** Matches check_every_s in config/features/overload.yaml; switches to the feed's overload.changed after the scaffold. */
export const LIVE_POLL_MS = 15_000

export const useOpsLive = () =>
  useQuery({ queryKey: ['ops-live'], queryFn: () => get<LiveLoad>('/ops/live'), refetchInterval: LIVE_POLL_MS, retry: false })

export type OverloadKey = keyof typeof dict.en

/** Stand-in until the scaffold's useT() merges i18n/features/*.json. */
export function useOverloadT() {
  const lang = useUi((s) => s.lang)
  const t = useCallback(
    (key: OverloadKey, vars?: Record<string, string | number>) => {
      const text = (dict[lang] as Partial<Record<OverloadKey, string>>)[key] ?? dict.en[key]
      return vars ? text.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m)) : text
    },
    [lang],
  )
  const dept = useCallback(
    (name: string) => {
      const key = `f.overload.dept.${name}`
      return key in dict.en ? t(key as OverloadKey) : name
    },
    [t],
  )
  /** The suggestion line in the reader's language; the server's English line if we have no translation for its key. */
  const suggestion = useCallback(
    (d: DepartmentLoad) => {
      if (!d.suggestion_key) return d.suggestion
      const key = `f.overload.suggest.${d.suggestion_key}`
      return key in dict.en ? t(key as OverloadKey, { department: dept(d.department) }) : d.suggestion
    },
    [t, dept],
  )
  return { t, dept, suggestion }
}
