/**
 * Translator for the ops page's own strings (i18n/features/l3-ops.json, keys `f.ops.*`).
 * Stand-in until the scaffold's i18n merges feature files into useT(); then this becomes `useT`.
 */
import { useCallback } from 'react'
import dict from '@/i18n/features/l3-ops.json'
import { useUi } from '@/store/ui'

export type OpsKey = keyof typeof dict.en

export function useOpsT() {
  const lang = useUi((s) => s.lang)
  return useCallback(
    (key: OpsKey, vars?: Record<string, string | number>) => {
      const text = (dict[lang] as Partial<Record<OpsKey, string>>)[key] ?? dict.en[key]
      return vars ? text.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m)) : text
    },
    [lang],
  )
}
