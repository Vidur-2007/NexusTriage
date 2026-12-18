/** F6 (L2): the visit's token on every queue row; on called rows the room and a "Seen" button. */
import { useMarkSeen, useTokenFor } from '@/api/features/l2-tokens'
import type { QueueItem } from '@/api/types'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export const order = 5

export default function L2Token({ item }: { item: QueueItem }) {
  const t = useT()
  const role = useUi((s) => s.role)
  const token = useTokenFor(item.visit_id)
  const seen = useMarkSeen()
  if (!token) return null
  const called = item.status === 'called'
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="tabular rounded-md bg-track px-1.5 py-0.5 font-semibold text-text">{t('f.tokens.tokenShort', { token: token.token })}</span>
      {called && token.room && <span className="text-accent">{t('f.tokens.calledTo', { room: token.room })}</span>}
      {called && (
        <button
          type="button"
          onClick={() => seen.mutate({ visitId: item.visit_id, role })}
          disabled={seen.isPending}
          className="rounded-md border hairline px-2 py-0.5 text-text hover:bg-track disabled:opacity-50"
        >
          {t('f.tokens.seen')}
        </button>
      )}
    </span>
  )
}
