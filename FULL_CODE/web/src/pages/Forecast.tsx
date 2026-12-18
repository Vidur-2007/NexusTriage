/**
 * F36 forecasts (L3): the hourly arrival forecast for a day from the train-day weekday profiles, its
 * holdout accuracy against "same weekday last week", live remaining capacity, and a simulated
 * staffing recommendation per weekday.
 */
import { useState } from 'react'
import { useCapacity, useForecast, useForecastEvaluation, useStaffingRecommendation } from '@/api/features/l3-forecast'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT } from '@/i18n'
import { AccuracyPanel, CapacityPanel, DayPanel, StaffingPanel } from './forecast/Panels'
import { Panel } from './ops/Panel'

function Loading({ error }: { error: boolean }) {
  const t = useT()
  return error ? <p className="text-sm text-l2">{t('f.forecast.error')}</p> : <div className="skeleton h-40" aria-label={t('f.forecast.loading')} />
}

export function Component() {
  const t = useT()
  const [date, setDate] = useState<string | null>(null)
  const day = useForecast(date)
  const ev = useForecastEvaluation()
  const cap = useCapacity()
  const staff = useStaffingRecommendation()

  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header className="flex flex-wrap items-end gap-4">
        <div className="mr-auto">
          <h1 className="font-display text-3xl font-semibold tracking-tight">{t('f.forecast.title')}</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted">{t('f.forecast.subtitle')}</p>
        </div>
        <label className="text-xs font-medium text-muted">
          {t('f.forecast.date')}
          <input type="date" value={date ?? day.data?.date ?? ''} onChange={(e) => setDate(e.target.value || null)} className="tabular ml-2 h-9 rounded-lg border hairline bg-surface px-2 text-sm text-text" />
        </label>
      </header>

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title={t('f.forecast.dayTitle')} source="pack">
          {day.data ? <DayPanel f={day.data} /> : <Loading error={day.isError} />}
        </Panel>
        <Panel title={t('f.forecast.capacityTitle')} source="queue">
          {cap.data ? <CapacityPanel c={cap.data} /> : <Loading error={cap.isError} />}
        </Panel>
        <Panel title={t('f.forecast.accuracyTitle')} source="pack">
          {ev.data ? <AccuracyPanel e={ev.data} /> : <Loading error={ev.isError} />}
        </Panel>
        <Panel title={t('f.forecast.staffingTitle')} source="simulation" tags={<SimulatedTag tooltip={t('f.forecast.staffingSim')} />}>
          {staff.data ? <StaffingPanel items={staff.data} /> : <Loading error={staff.isError} />}
        </Panel>
      </div>
      <p className="text-xs text-muted">{t('f.forecast.sources')}</p>
    </div>
  )
}
