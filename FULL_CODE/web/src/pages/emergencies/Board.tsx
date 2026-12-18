/** F3: the day's emergency board (Level 1/2 and nurse-now visits). Owner: L1. */
import { BellRing, CheckCircle2, Megaphone } from 'lucide-react'
import type { BoardCase } from '@/api/features/l1-emergency'
import { LevelBadge } from '@/components/LevelBadge'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { asLevel, fmtMinutes } from './levels'

function AlertState({ c }: { c: BoardCase }) {
  const t = useT()
  if (!c.alert_status) return null
  const live = c.alert_status === 'open' || c.alert_status === 'escalated'
  return (
    <span className={cn('inline-flex items-center gap-1', c.alert_status === 'escalated' ? 'text-l1' : live ? 'text-l2' : 'text-muted')}>
      <BellRing aria-hidden className="size-3.5" />
      {t(`f.emergency.alert.${c.alert_status}`)}
      {c.alert_simulated && c.alert_status === 'acked' && <SimulatedTag tooltip={t('f.alerts.simulatedAck')} />}
    </span>
  )
}

export function Board({ cases, selected, onSelect }: { cases: BoardCase[]; selected?: string; onSelect: (id: string) => void }) {
  const t = useT()
  return (
    <ul className="space-y-2" aria-label={t('f.emergency.board')}>
      {cases.map((c) => {
        const level = asLevel(c.level)
        const seen = c.status === 'seen'
        return (
          <li key={c.visit_id}>
            <button
              type="button"
              aria-current={selected === c.visit_id || undefined}
              onClick={() => onSelect(c.visit_id)}
              className={cn(
                'grid w-full grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-1 rounded-xl border bg-surface/70 px-3 py-2.5 text-left',
                selected === c.visit_id ? 'border-accent' : 'hairline',
                seen && 'opacity-70',
              )}
            >
              {level != null ? <LevelBadge level={level} size="sm" /> : <span />}
              <span className="tabular truncate text-sm">{c.visit_id}</span>
              <span className={cn('tabular text-right text-sm', seen ? 'text-muted' : 'font-medium')}>
                {seen ? t('f.emergency.waitedSeen', { wait: fmtMinutes(c.waited_min) }) : t('f.emergency.waiting', { wait: fmtMinutes(c.waited_min) })}
              </span>
              <span className="col-span-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                <span>{c.department || t('f.emergency.nurseToAssess')}</span>
                {c.red_flags.slice(0, 2).map((f) => <span key={f} className="tabular">{f}</span>)}
                <AlertState c={c} />
                {c.status === 'called' && <span className="inline-flex items-center gap-1"><Megaphone aria-hidden className="size-3.5" />{t('f.emergency.called')}</span>}
                {seen && <span className="inline-flex items-center gap-1"><CheckCircle2 aria-hidden className="size-3.5" />{t('f.emergency.seen')}</span>}
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
