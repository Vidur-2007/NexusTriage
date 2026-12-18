/** F4 (L2): "Position 14 · expected wait about 12 min (8–17 min)" on the console result card. */
import { Clock } from 'lucide-react'
import { fmtMinutes, useWaitFor } from '@/api/features/l2-waits'
import type { TriageResult } from '@/api/types'
import { useT } from '@/i18n'

export const order = 40

export default function L2ResultWait({ result }: { result: TriageResult }) {
  const t = useT()
  const est = useWaitFor(result.visit_id)
  if (!est) return null
  return (
    <p className="flex items-center gap-2 text-sm text-muted" title={t('f.waits.resultHint', { assumes: t('f.waits.assumes') })}>
      <Clock aria-hidden className="size-4 text-accent" />
      <span className="tabular">
        {t('f.waits.result', {
          pos: est.position,
          min: fmtMinutes(est.minutes_p50),
          p10: Math.round(est.minutes_p10),
          p90: Math.round(est.minutes_p90),
        })}
      </span>
    </p>
  )
}
