/** F5 (L2): a small "3 due for re-check" counter on every app page, linking to the queue filtered to them. */
import { Stethoscope } from 'lucide-react'
import { Link } from 'react-router'
import { useReassess } from '@/api/features/l2-waits'
import { useT } from '@/i18n'

export const order = 40

export default function L2ReassessCounter() {
  const t = useT()
  const { data } = useReassess()
  const n = data?.due.length ?? 0
  if (n === 0) return null
  return (
    <Link
      to="/queue?filter=recheck"
      className="fixed bottom-4 left-4 z-40 inline-flex items-center gap-2 rounded-full border border-l3/60 bg-surface px-3 py-1.5 text-sm font-medium text-l3 shadow-lg hover:bg-l3/15"
    >
      <Stethoscope aria-hidden className="size-4" />
      {t('f.reassess.counter', { n })}
      {data && data.unattended > 0 && <span className="rounded-full bg-l1/20 px-1.5 text-xs text-l1">{data.unattended}</span>}
    </Link>
  )
}
