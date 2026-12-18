/**
 * F6 (L2): the visit's token on every queue row; on called rows the room, "Seen" and (F31) "Not present".
 * A row counts as called while its token carries a call: a doctor's level change keeps the patient in the room.
 */
import { toast } from 'sonner'
import { useMarkSeen, useNotPresent, useTokenFor } from '@/api/features/l2-tokens'
import type { QueueItem } from '@/api/types'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export const order = 5

const btn = 'rounded-md border hairline px-2 py-0.5 text-text hover:bg-track disabled:opacity-50'

export default function L2Token({ item }: { item: QueueItem }) {
  const t = useT()
  const role = useUi((s) => s.role)
  const token = useTokenFor(item.visit_id)
  const seen = useMarkSeen()
  const missed = useNotPresent()
  if (!token) return null
  const called = !!token.called_at && !!token.room
  const notPresent = () =>
    missed.mutate(
      { visitId: item.visit_id, role },
      {
        onSuccess: (r) =>
          r.left
            ? toast.warning(t('f.tokens.leftToast', { token: r.token }))
            : toast.success(t('f.tokens.missedToast', { token: r.token, n: r.missed_count, max: r.max_missed, min: r.recall_after_min })),
        onError: (e) => toast.error(e.message),
      },
    )
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="tabular rounded-md bg-track px-1.5 py-0.5 font-semibold text-text">{t('f.tokens.tokenShort', { token: token.token })}</span>
      {called && <span className="text-accent">{t('f.tokens.calledTo', { room: token.room })}</span>}
      {called && (
        <>
          <button type="button" onClick={() => seen.mutate({ visitId: item.visit_id, role })} disabled={seen.isPending} className={btn}>
            {t('f.tokens.seen')}
          </button>
          <button type="button" onClick={notPresent} disabled={missed.isPending} className={btn}>
            {t('f.tokens.notPresent')}
          </button>
        </>
      )}
    </span>
  )
}
