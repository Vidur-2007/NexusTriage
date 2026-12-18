import { AnimatePresence, motion } from 'motion/react'
import type { QueueItem } from '@/api/types'
import { FlagPill } from '@/components/FlagPill'
import { LevelBadge } from '@/components/LevelBadge'
import { QueueRowSlots } from '@/components/slots/QueueRowSlots'
import { LANE_ORDER, LEVELS, type LevelKey } from '@/design/levels'
import { springs } from '@/design/motion'
import { cn } from '@/lib/cn'

const STATUS: Record<string, string> = { waiting: 'waiting', accepted: 'accepted', escalated: 'escalated', overridden: 'overridden', remeasure: 're-measure', called: 'called' }

function fmtWait(min: number) {
  if (min < 60) return `${Math.round(min)} min`
  return `${Math.floor(min / 60)} h ${String(Math.round(min % 60)).padStart(2, '0')}`
}

function Row({ item }: { item: QueueItem }) {
  return (
    <motion.li
      layout
      layoutId={`queue-${item.visit_id}`}
      initial={{ opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, x: 16 }}
      transition={springs.ui}
      data-overdue={item.overdue || undefined}
      className={cn(
        'grid grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-1 rounded-xl border bg-surface/70 px-3 py-2.5 sm:grid-cols-[auto_9rem_1fr_auto_auto]',
        item.overdue ? 'border-l1/60 shadow-[0_0_24px_-6px_var(--color-l1)]' : 'hairline',
      )}
    >
      <LevelBadge level={item.level} size="sm" layoutId={`level-${item.visit_id}`} />
      <span className="tabular truncate text-sm">{item.visit_id}</span>
      <span className="col-span-3 flex min-w-0 flex-wrap items-center gap-1.5 text-sm text-muted sm:col-span-1">
        {item.department || 'Nurse to assess'}
        {item.red_flags.slice(0, 2).map((f) => <FlagPill key={f} code={f} />)}
        {item.level !== item.triaged_level && <span className="text-xs">(suggested {String(item.triaged_level) === 'ABSTAIN' ? 'nurse' : `L${String(item.triaged_level)}`})</span>}
      </span>
      <span className="hidden text-xs text-muted sm:inline">{STATUS[item.status] ?? item.status}</span>
      <span className={cn('tabular text-right text-sm', item.overdue ? 'font-semibold text-l1' : 'text-muted')}>
        {item.overdue && <span className="sr-only">Overdue: </span>}
        {fmtWait(item.waited_min)}
      </span>
      <QueueRowSlots item={item} />
    </motion.li>
  )
}

/** Lanes in the queue's priority order (backend nexus/db/queue.py): Level 1, nurse now, then 2–5. */
export function QueueLanes({ items }: { items: QueueItem[] }) {
  return (
    <div className="space-y-5">
      {LANE_ORDER.map((key: LevelKey) => {
        const lane = items.filter((i) => String(i.level) === key)
        const meta = LEVELS[key]
        const overdue = lane.filter((i) => i.overdue).length
        return (
          <section key={key} aria-label={`${meta.name}: ${lane.length} waiting`}>
            <h2 className="mb-2 flex items-center gap-2 text-sm font-medium" style={{ color: meta.color }}>
              <meta.icon aria-hidden className="size-4" />
              {key === 'ABSTAIN' ? 'Nurse now' : `Level ${key} · ${meta.name}`}
              <span className="tabular text-muted">{lane.length}</span>
              {overdue > 0 && <span className="tabular rounded-full bg-l1/15 px-2 py-0.5 text-xs text-l1">{overdue} overdue</span>}
              <span className="ml-auto text-xs font-normal text-muted">target {meta.target.toLowerCase()}</span>
            </h2>
            <ul className="space-y-1.5">
              <AnimatePresence initial={false}>
                {lane.map((i) => <Row key={i.visit_id} item={i} />)}
              </AnimatePresence>
              {lane.length === 0 && <li className="rounded-xl border border-dashed hairline px-3 py-2 text-xs text-muted">Nobody waiting</li>}
            </ul>
          </section>
        )
      })}
    </div>
  )
}
