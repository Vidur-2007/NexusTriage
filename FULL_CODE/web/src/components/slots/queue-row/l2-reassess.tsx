/** F5 (L2): amber "Re-check vitals" when a re-check is due (opens the console in re-check mode); red "Unattended". */
import { Link } from 'react-router'
import { dueText, useDueFor } from '@/api/features/l2-waits'
import type { QueueItem } from '@/api/types'
import { useT } from '@/i18n'

export const order = 20

export default function L2Reassess({ item }: { item: QueueItem }) {
  const t = useT()
  const due = useDueFor(item.visit_id)
  if (!due) return null
  return (
    <span className="inline-flex items-center gap-1.5">
      <Link
        to={`/console?load=${encodeURIComponent(item.visit_id)}&recheck=1`}
        title={dueText(t, due)}
        className="rounded-md border border-l3/60 bg-l3/15 px-2 py-0.5 font-medium text-l3 hover:bg-l3/25"
      >
        {t('f.reassess.button')}
      </Link>
      {due.unattended && (
        <span title={t('f.reassess.unattendedHint')} className="rounded-md bg-l1/15 px-2 py-0.5 font-semibold text-l1">
          {t('f.reassess.unattended')}
        </span>
      )}
    </span>
  )
}
