/** F3: "Journey" link on each queue row, opening the visit's timeline. Owner: L1. */
import { Route } from 'lucide-react'
import { Link } from 'react-router'
import { journeyHref } from '@/api/features/l1-emergency'
import type { QueueRowSlotProps } from '@/components/slots/QueueRowSlots'
import { useT } from '@/i18n'

export const order = 90

export default function QueueRowJourney({ item }: QueueRowSlotProps) {
  const t = useT()
  return (
    <Link
      to={journeyHref(item.visit_id)}
      aria-label={`${t('f.emergency.journey')}: ${item.visit_id}`}
      className="ml-auto inline-flex items-center gap-1 text-muted underline-offset-4 hover:text-text hover:underline"
    >
      <Route aria-hidden className="size-3.5" />
      {t('f.emergency.journey')}
    </Link>
  )
}
