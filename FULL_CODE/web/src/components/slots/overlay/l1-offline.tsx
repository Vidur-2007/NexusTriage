/**
 * F29 overlay: keeps the offline rule cache fresh while the server answers, shows how many forms wait in
 * the outbox (beside the offline banner, which is not L1's file), and sends them in order once the server
 * is back, with a toast per result. Owner: L1 (01-LAPTOP-1-SPEC.md F29).
 */
import { useQueryClient } from '@tanstack/react-query'
import { Inbox } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { toast } from 'sonner'
import { useHealth } from '@/api/hooks'
import { useT } from '@/i18n'
import { refreshOfflineCache } from '@/lib/offline/cache'
import { flushOutbox, useOutboxCount, useOutboxSending } from '@/lib/offline/outbox'

export const order = 20

const REFRESH_MS = 10 * 60_000

export default function OfflineOutbox() {
  const t = useT()
  const qc = useQueryClient()
  const health = useHealth()
  const waiting = useOutboxCount()
  const refreshed = useRef(0)
  const sending = useOutboxSending()
  const up = health.isSuccess && !health.isError

  useEffect(() => {
    if (!up || Date.now() - refreshed.current < REFRESH_MS) return
    refreshed.current = Date.now()
    void refreshOfflineCache()
  }, [up, health.dataUpdatedAt])

  useEffect(() => {
    if (!up || waiting === 0) return
    void flushOutbox().then((r) => {
      for (const { item, result } of r.sent) {
        const level = result.level === 'ABSTAIN' ? t('f.offline.nurse') : `Level ${result.level}`
        toast.success(t('f.offline.synced', { id: result.visit_id, level, floor: item.floor ?? '–' }))
      }
      for (const { detail } of r.rejected) toast.error(t('f.offline.rejected', { detail }))
      if (r.sent.length) void qc.invalidateQueries({ queryKey: ['queue'] })
    })
  }, [up, waiting, health.dataUpdatedAt, qc, t])

  if (waiting === 0) return null
  return (
    <div role="status" data-outbox={waiting} className="fixed bottom-20 left-4 z-40 flex items-center gap-2 rounded-full border-2 border-abstain/60 bg-bg/95 px-4 py-2 text-sm shadow-lg">
      <Inbox aria-hidden className="size-4 text-abstain" />
      {t(sending ? 'f.offline.sending' : 'f.offline.waiting', { n: waiting })}
    </div>
  )
}
