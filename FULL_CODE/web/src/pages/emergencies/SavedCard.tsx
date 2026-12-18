/** F3: "Seen N min earlier than first-come-first-served". FCFS start is real (data pack); the Nexus start is simulated. Owner: L1. */
import { Timer } from 'lucide-react'
import { clockTime, type CaseTimeline } from '@/api/features/l1-emergency'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT } from '@/i18n'
import { fmtMinutes } from './levels'

export function SavedCard({ timeline }: { timeline: CaseTimeline }) {
  const t = useT()
  const c = timeline.comparison
  if (!c) {
    return (
      <p className="rounded-xl border hairline bg-surface/60 px-4 py-3 text-sm text-muted">
        {t('f.emergency.noComparison')} <span className="block text-xs">{timeline.comparison_note}</span>
      </p>
    )
  }
  const saved = c.minutes_saved
  const headline =
    Math.abs(saved) < 0.5
      ? t('f.emergency.sameTime')
      : saved > 0
        ? t('f.emergency.savedEarlier', { min: fmtMinutes(saved) })
        : t('f.emergency.savedLater', { min: fmtMinutes(saved) })
  return (
    <section aria-label={t('f.emergency.savedTitle')} data-testid="saved-card" className="rounded-xl border border-accent/50 bg-accent/10 px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <Timer aria-hidden className="size-5 text-accent" />
        <h2 className="mr-auto text-lg font-semibold">{headline}</h2>
        <SimulatedTag tooltip={t('f.emergency.simulatedHint', { doctors: c.doctors })} />
      </div>
      <p className="mt-1 text-xs text-muted">{t('f.emergency.savedSource', { doctors: c.doctors })}</p>
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <dt className="text-muted">{t('f.emergency.fcfsStart')}</dt>
        <dd className="tabular">{clockTime(c.fcfs_start)} · {t('f.emergency.waitOf', { wait: fmtMinutes(c.fcfs_wait_min) })} <span className="text-xs text-muted">({t('f.emergency.real')})</span></dd>
        <dt className="text-muted">{t('f.emergency.nexusStart')}</dt>
        <dd className="tabular">{clockTime(c.nexus_start_simulated)} · {t('f.emergency.waitOf', { wait: fmtMinutes(c.nexus_wait_min_simulated) })} <span className="text-xs text-muted">({t('simulated.label')})</span></dd>
      </dl>
    </section>
  )
}
