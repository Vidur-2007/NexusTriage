/**
 * F38 patient-safety board (L3): one card per safety source for a day. A card whose source has no rows
 * says "no data yet" and why, never zeros. Incidents and near misses are reported here (anonymous
 * option) and reviewed; both are audited on the server.
 */
import { useState } from 'react'
import { useSafetyBoard, type Metric, type Section } from '@/api/features/l3-safetyboard'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'
import { IncidentList } from './safetyboard/Incidents'

function useMetricT() {
  const t = useT()
  const label = (k: string) => {
    const key = `f.safetyboard.m.${k}`
    return t(key as MessageKey) === key ? k.replace(/_/g, ' ') : t(key as MessageKey)
  }
  const value = (m: Metric) => {
    if (m.value == null) return '—'
    if (m.unit === 'share' && typeof m.value === 'number') return `${Math.round(m.value * 100)}%`
    if (m.unit === 'min') return `${m.value} ${t('f.safetyboard.min')}`
    return String(m.value)
  }
  return { t, label, value }
}

function Card({ s }: { s: Section }) {
  const { t, label, value } = useMetricT()
  const title = t(`f.safetyboard.sec.${s.key}`)
  return (
    <section aria-label={title} data-section={s.key} data-available={s.available} className="rounded-[14px] border hairline bg-surface/60 p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-xs font-medium uppercase tracking-wider text-muted">{title}</h2>
        <span className="flex items-center gap-1.5">
          {s.simulated && <SimulatedTag tooltip={t('f.safetyboard.simAlerts')} />}
          <span className="rounded-full border hairline px-2 py-0.5 text-[11px] text-muted" title={t('f.safetyboard.sourceHint')}>{s.source}</span>
        </span>
      </div>
      {!s.available ? (
        <p className="text-sm text-muted">{t('f.safetyboard.noData')} <span className="text-xs">({t(`f.safetyboard.why.${s.key}`)})</span></p>
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm sm:grid-cols-3">
            {s.metrics.map((m) => (
              <div key={m.key}>
                <dt className="text-xs text-muted">{label(m.key)}</dt>
                <dd className={cn('tabular font-medium', (m.key === 'unattended' || m.key === 'left_without_being_seen' || m.key === 'overdue_level_1') && Number(m.value) > 0 && 'text-l1')}>{value(m)}</dd>
              </div>
            ))}
          </dl>
          {s.rules.length > 0 && (
            <table className="tabular mt-3 w-full text-xs">
              <thead className="text-left text-muted"><tr><th className="py-0.5 font-medium">{t('f.safetyboard.rule')}</th><th className="px-2 font-medium">{t('f.safetyboard.perDay')}</th><th className="px-2 font-medium">{t('f.safetyboard.perHoldout')}</th></tr></thead>
              <tbody>
                {s.rules.map((r) => (
                  <tr key={r.rule_id} className="border-t hairline"><td className="py-0.5">{r.rule_id}</td><td className="px-2">{r.day_per_100.toFixed(1)}</td><td className="px-2">{r.holdout_per_100 == null ? '—' : r.holdout_per_100.toFixed(1)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </section>
  )
}

export function Component() {
  const t = useT()
  const [date, setDate] = useState<string | null>(null)
  const b = useSafetyBoard(date)
  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header className="flex flex-wrap items-end gap-4">
        <div className="mr-auto">
          <h1 className="font-display text-3xl font-semibold tracking-tight">{t('f.safetyboard.title')}</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted">{t('f.safetyboard.subtitle')}</p>
        </div>
        <label className="text-xs font-medium text-muted">
          {t('f.safetyboard.date')}
          <input type="date" value={date ?? b.data?.date ?? ''} onChange={(e) => setDate(e.target.value || null)} className="tabular ml-2 h-9 rounded-lg border hairline bg-surface px-2 text-sm text-text" />
        </label>
      </header>
      {b.isError ? (
        <p className="text-sm text-l2">{t('f.safetyboard.error')}</p>
      ) : !b.data ? (
        <div className="skeleton h-48" aria-label={t('f.safetyboard.loading')} />
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{b.data.sections.map((s) => <Card key={s.key} s={s} />)}</div>
      )}
      <section aria-label={t('f.safetyboard.incidents')} className="rounded-[14px] border hairline bg-surface/60 p-5">
        <h2 className="mb-3 text-xs font-medium uppercase tracking-wider text-muted">{t('f.safetyboard.incidents')}</h2>
        <IncidentList />
      </section>
    </div>
  )
}
