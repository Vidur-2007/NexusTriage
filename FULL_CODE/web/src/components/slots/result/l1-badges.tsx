/** F27 risk badges on the result card: infant, child, elderly, pregnant, postpartum, insulin, chemotherapy, ambulance. Owner: L1. */
import { ShieldAlert } from 'lucide-react'
import { useRiskBadges } from '@/api/features/l1-risk'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { useT, type MessageKey } from '@/i18n'

export const order = 5

export default function ResultBadges({ result }: ResultSlotProps) {
  const t = useT()
  const { data } = useRiskBadges(result.visit_id)
  if (!data?.length) return null
  return (
    <ul aria-label={t('f.risk.badges')} className="flex flex-wrap gap-1.5">
      {data.map((b) => (
        <li key={b.code} data-badge={b.code} title={b.label} className="inline-flex items-center gap-1 rounded-full border border-violet/50 bg-violet/10 px-2.5 py-0.5 text-xs">
          <ShieldAlert aria-hidden className="size-3.5 text-violet" />
          {t(`f.risk.badge.${b.code}` as MessageKey)}
        </li>
      ))}
    </ul>
  )
}
