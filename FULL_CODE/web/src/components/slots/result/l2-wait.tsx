/**
 * F4 (L2): "Position 14 · expected wait about 12 min (8–17 min)" on the console result card, and (F34) why:
 * emergencies that arrived later and are ahead, busier than usual, a room on break (simulated).
 */
import { Clock } from 'lucide-react'
import { fmtMinutes, reasonText, useDelayReasons, useWaitFor } from '@/api/features/l2-waits'
import type { TriageResult } from '@/api/types'
import { useT } from '@/i18n'

export const order = 40

export default function L2ResultWait({ result }: { result: TriageResult }) {
  const t = useT()
  const est = useWaitFor(result.visit_id)
  const reasons = useDelayReasons(est ? result.visit_id : '').data ?? []
  if (!est) return null
  return (
    <div className="space-y-0.5">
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
      {reasons.length > 0 && (
        <p className="pl-6 text-xs text-muted" data-testid="l2-wait-reasons">
          {t('f.waits.why')}: {reasons.map((r) => reasonText(t, r)).join(' · ')}
        </p>
      )}
    </div>
  )
}
