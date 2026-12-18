/**
 * F3 emergency board, case timeline and replay (docs/specs/features/01-LAPTOP-1-SPEC.md F3). Owner: L1.
 * Left: the queue day's Level 1/2 and nurse-now visits, live via the feed. Right: the selected visit's
 * journey and, for a visit from the data pack, minutes saved against first-come-first-served (FCFS time from
 * the pack; Nexus time simulated). `?visit=<id>` selects a visit (the "Journey" links), emergency or not.
 */
import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { emergencyKeys, useCaseTimeline, useEmergencyBoard } from '@/api/features/l1-emergency'
import { useFeed } from '@/api/feed'
import { LevelBadge } from '@/components/LevelBadge'
import { useT } from '@/i18n'
import { Board } from './emergencies/Board'
import { asLevel } from './emergencies/levels'
import { SavedCard } from './emergencies/SavedCard'
import { Steps } from './emergencies/Steps'

const FEED_TYPES = ['upsert', 'remove', 'alerts.*'] as const

export function Component() {
  const t = useT()
  const qc = useQueryClient()
  const [params, setParams] = useSearchParams()
  const visit = params.get('visit') ?? undefined
  const [notSeen, setNotSeen] = useState(false)
  const board = useEmergencyBoard()
  const timeline = useCaseTimeline(visit)

  // Live: refresh at most once a second however busy a 60x replay gets.
  const pending = useRef<ReturnType<typeof setTimeout> | null>(null)
  const onFeed = useCallback(() => {
    if (pending.current) return
    pending.current = setTimeout(() => {
      pending.current = null
      void qc.invalidateQueries({ queryKey: emergencyKeys.all })
    }, 1000)
  }, [qc])
  useFeed(onFeed, FEED_TYPES)

  const cases = useMemo(() => (board.data?.cases ?? []).filter((c) => !notSeen || c.status !== 'seen'), [board.data, notSeen])
  const tl = timeline.data
  const level = tl ? asLevel(tl.level) : null

  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header className="flex flex-wrap items-center gap-4">
        <h1 className="mr-auto font-display text-3xl font-semibold tracking-tight">{t('f.emergency.title')}</h1>
        {board.data && <span className="tabular text-sm text-muted">{t('f.emergency.day', { date: board.data.date, n: board.data.cases.length })}</span>}
      </header>
      <div className="grid gap-6 lg:grid-cols-[minmax(20rem,26rem)_1fr]">
        <section aria-label={t('f.emergency.board')} className="space-y-3">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={notSeen} onChange={(e) => setNotSeen(e.target.checked)} />
            {t('f.emergency.notSeen')}
          </label>
          {board.isPending && <div className="skeleton h-16 rounded-xl" />}
          {board.isError && <p className="text-l1">{t('f.emergency.loadFailed')}</p>}
          {board.data && cases.length === 0 && <p className="text-sm text-muted">{t('f.emergency.empty')}</p>}
          <Board cases={cases} selected={visit} onSelect={(id) => setParams({ visit: id })} />
        </section>
        <section aria-label={t('f.emergency.case')} className="space-y-4">
          {!visit && <p className="text-sm text-muted">{t('f.emergency.pick')}</p>}
          {visit && timeline.isPending && <div className="skeleton h-40 rounded-xl" />}
          {visit && timeline.isError && <p className="text-l1">{t('f.emergency.notFound', { id: visit })}</p>}
          {tl && (
            <>
              <div className="flex flex-wrap items-center gap-3">
                {level != null && <LevelBadge level={level} size="sm" />}
                <span className="tabular font-medium">{tl.visit_id}</span>
                <span className="text-sm text-muted">{tl.department}</span>
              </div>
              <SavedCard timeline={tl} />
              <Steps events={tl.events} />
            </>
          )}
        </section>
      </div>
    </div>
  )
}
