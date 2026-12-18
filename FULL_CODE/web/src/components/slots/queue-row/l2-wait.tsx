/** F4 (L2): "~12 min" expected wait (p50) on each waiting row; the p10–p90 band and position in the tooltip. */
import { fmtMinutes, useWaitFor } from '@/api/features/l2-waits'
import type { QueueItem } from '@/api/types'
import { useT } from '@/i18n'

export const order = 10

export default function L2Wait({ item }: { item: QueueItem }) {
  const t = useT()
  const est = useWaitFor(item.visit_id)
  if (!est) return null
  const hint = t('f.waits.rowHint', {
    p10: Math.round(est.minutes_p10),
    p90: Math.round(est.minutes_p90),
    pos: est.position,
    assumes: t('f.waits.assumes'),
  })
  return (
    <span title={hint} className="tabular rounded-md border hairline px-1.5 py-0.5 text-muted" data-testid="l2-wait">
      {t('f.waits.row', { min: fmtMinutes(est.minutes_p50) })}
      <span className="sr-only">. {hint}</span>
    </span>
  )
}
