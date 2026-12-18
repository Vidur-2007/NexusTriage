/** F3: "Journey" link from the console result card to the visit's timeline on the emergency board. Owner: L1. */
import { Route } from 'lucide-react'
import { Link } from 'react-router'
import { journeyHref } from '@/api/features/l1-emergency'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { useT } from '@/i18n'

export const order = 90

export default function ResultJourney({ result }: ResultSlotProps) {
  const t = useT()
  return (
    <Link to={journeyHref(result.visit_id)} className="inline-flex items-center gap-1.5 text-sm text-accent underline-offset-4 hover:underline">
      <Route aria-hidden className="size-4" />
      {t('f.emergency.journey')}
    </Link>
  )
}
