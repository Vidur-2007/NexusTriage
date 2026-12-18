/** F9 department load and overload alerts (L3): types, the /api/ops/live poll and the feature's translator. */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { get } from '@/api/client'
import { useFeed } from '@/api/feed'
import { useT, type MessageKey } from '@/i18n'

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

/** Matches check_every_s in config/features/overload.yaml: the queue clock moves the window even without events. */
export const LIVE_POLL_MS = 15_000

/** Live load, polled; an `overload.changed` feed event refreshes it at once. */
export function useOpsLive() {
  const qc = useQueryClient()
  useFeed(() => void qc.invalidateQueries({ queryKey: ['ops-live'] }), ['overload.*'])
  return useQuery({ queryKey: ['ops-live'], queryFn: () => get<LiveLoad>('/ops/live'), refetchInterval: LIVE_POLL_MS, retry: false })
}

/** The feature's strings, department names and the translated suggestion line. */
export function useOverloadT() {
  const t = useT()
  const has = useCallback((key: MessageKey) => t(key) !== key, [t])
  const dept = useCallback((name: string) => (has(`f.overload.dept.${name}`) ? t(`f.overload.dept.${name}`) : name), [t, has])
  /** The suggestion line in the reader's language; the server's English line if we have no translation for its key. */
  const suggestion = useCallback(
    (d: DepartmentLoad) => {
      if (!d.suggestion_key) return d.suggestion
      const key: MessageKey = `f.overload.suggest.${d.suggestion_key}`
      return has(key) ? t(key, { department: dept(d.department) }) : d.suggestion
    },
    [t, dept, has],
  )
  return { t, dept, suggestion }
}
