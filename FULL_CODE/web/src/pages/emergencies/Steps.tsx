/**
 * F3: the visit's journey as a vertical step list with times and the gap since the previous step.
 * "Replay" plays it back at 10x queue time (a 55 s acknowledgement takes 5.5 s); a single gap is capped at
 * MAX_STEP_MS (replay.ts) so a long wait does not stall a demo. Reduced motion shows every step at once. Owner: L1.
 */
import { Play } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { clockTime, type TimelineEvent } from '@/api/features/l1-emergency'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useMotionLevel } from '@/lib/useMotionLevel'
import { fmtMinutes } from './levels'
import { stepDelay } from './replay'

const DOT: Partial<Record<TimelineEvent['kind'], string>> = {
  arrived: 'bg-muted', alert_raised: 'bg-l2', alert_escalated: 'bg-l1', alert_acked: 'bg-l4', called: 'bg-accent', seen: 'bg-l4',
}

export function Steps({ events }: { events: TimelineEvent[] }) {
  const t = useT()
  const reduced = useMotionLevel('work') === 'reduced'
  // A replay belongs to the events it started on: new events (a refetch, another visit) end it.
  const [play, setPlay] = useState<{ events: TimelineEvent[]; shown: number } | null>(null)
  const shown = play && play.events === events ? play.shown : events.length
  const playing = shown < events.length

  useEffect(() => {
    if (!playing) return
    const id = setTimeout(() => setPlay({ events, shown: shown + 1 }), stepDelay(events, shown))
    return () => clearTimeout(id)
  }, [playing, shown, events])

  return (
    <section aria-label={t('f.emergency.timeline')}>
      <div className="mb-3 flex items-center gap-2">
        <h2 className="mr-auto font-medium">{t('f.emergency.timeline')}</h2>
        <button
          type="button"
          disabled={events.length === 0 || playing}
          onClick={() => setPlay({ events, shown: reduced ? events.length : 0 })}
          className="inline-flex items-center gap-1.5 rounded-lg border hairline px-3 py-1 text-sm disabled:opacity-50"
        >
          <Play aria-hidden className="size-3.5" />
          {playing ? t('f.emergency.replaying') : t('f.emergency.replay')}
        </button>
      </div>
      {events.length === 0 && <p className="text-sm text-muted">{t('f.emergency.noEvents')}</p>}
      <ol className="relative space-y-3 border-l hairline pl-5" aria-live={playing ? 'polite' : undefined}>
        <AnimatePresence initial={false}>
          {events.slice(0, shown).map((e, i) => {
            const gap = i > 0 ? (Date.parse(e.ts) - Date.parse(events[i - 1]!.ts)) / 60_000 : 0 // from the times, not the rounded minutes
            return (
              <motion.li
                key={`${e.kind}-${e.ts}-${i}`}
                initial={reduced ? false : { opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                className="relative"
              >
                <span aria-hidden className={cn('absolute -left-[26px] top-1.5 size-2.5 rounded-full ring-4 ring-bg', DOT[e.kind] ?? 'bg-text')} />
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <span className="tabular text-sm font-medium">{clockTime(e.ts)}</span>
                  <span className="text-sm">{e.label}</span>
                  {e.simulated && <SimulatedTag tooltip={t('f.alerts.simulatedAck')} />}
                </div>
                <div className="tabular text-xs text-muted">
                  {t('f.emergency.fromArrival', { min: fmtMinutes(e.minutes_from_arrival) })}
                  {i > 0 && gap * 60 >= 1 && <> · +{gap < 1 ? `${Math.round(gap * 60)} s` : fmtMinutes(gap)}</>}
                </div>
              </motion.li>
            )
          })}
        </AnimatePresence>
      </ol>
    </section>
  )
}
