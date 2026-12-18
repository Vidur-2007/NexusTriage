/** OPD operations dashboard (L3 F8): one pack day, with each panel saying where its numbers come from. */
import { Activity, Clock, Hand, Printer, Siren, Timer, Users } from 'lucide-react'
import { useState } from 'react'
import { useOpsDay, useOpsOverview, type Count, type OpsDay, type Source } from '@/api/features/l3-ops'
import { briefingUrl } from '@/api/features/l3-trends'
import { useLabels } from '@/i18n/labels'
import { BarList, DayStrip, Heatmap, HourBars, LevelMix } from './ops/charts'
import { hh } from './ops/format'
import { LivePanel } from './ops/LivePanel'
import { TrendsPanel } from './ops/TrendsPanel'
import { AskPanel } from './ops/AskPanel'
import { FlowPanel, SummariesPanel, TimesPanel, VisitSearchBox } from './ops/Extras'
import { Panel, SourceChip } from './ops/Panel'
import { useT, type MessageKey } from '@/i18n'


const countRows = (items: Count[], label: (k: string) => string = (k) => k) => items.map((i) => ({ key: i.key, label: label(i.key), count: i.count, share: i.share }))

const DEFAULT_DATE = '2026-08-25'

function Kpi({ icon: Icon, label, value, source }: { icon: typeof Users; label: string; value: string; source: Source }) {
  return (
    <div className="rounded-[14px] border hairline bg-surface/60 p-4">
      <div className="flex items-center justify-between gap-2 text-xs text-muted">
        <span className="flex items-center gap-1.5"><Icon aria-hidden className="size-3.5" /> {label}</span>
        <SourceChip source={source} />
      </div>
      <p className="tabular mt-2 font-display text-2xl font-semibold">{value}</p>
    </div>
  )
}

function Kpis({ day }: { day: OpsDay }) {
  const t = useT()
  const w = day.fcfs_vs_nexus
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
      <Kpi icon={Users} label={t('f.ops.kpi.arrivals')} value={day.arrivals.value.toLocaleString()} source={day.arrivals.source} />
      <Kpi icon={Siren} label={t('f.ops.kpi.emergencies')} value={String(day.emergencies.value)} source={day.emergencies.source} />
      <Kpi icon={Hand} label={t('f.ops.kpi.abstains')} value={String(day.abstains.value)} source={day.abstains.source} />
      <Kpi icon={Clock} label={t('f.ops.kpi.peak')} value={day.peak_hour.hour == null ? '—' : t('f.ops.kpi.peakValue', { hour: hh(day.peak_hour.hour), count: day.peak_hour.count })} source={day.peak_hour.source} />
      {w && <Kpi icon={Timer} label={t('f.ops.kpi.wait')} value={t('f.ops.kpi.waitValue', { fcfs: w.emergency_median.fcfs.toFixed(0), nexus: w.emergency_median.nexus.toFixed(1) })} source={w.source} />}
    </div>
  )
}

export function Component() {
  const t = useT()
  const { option } = useLabels()
  const [date, setDate] = useState(DEFAULT_DATE)
  const overview = useOpsOverview()
  const day = useOpsDay(date)
  const lang = (k: string) => (`f.ops.lang.${k}` in LANG_KEYS ? t(`f.ops.lang.${k}` as MessageKey) : k)
  const d = day.data

  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header className="flex flex-wrap items-end gap-4">
        <div className="mr-auto">
          <h1 className="font-display text-3xl font-semibold tracking-tight">{t('f.ops.title')}</h1>
          <p className="mt-1 text-sm text-muted">{t('f.ops.subtitle')}</p>
        </div>
        <label className="text-xs font-medium text-muted">
          {t('f.ops.day')}
          <select value={date} onChange={(e) => setDate(e.target.value)} className="tabular ml-2 h-9 rounded-lg border hairline bg-surface px-2 text-sm text-text">
            {(overview.data?.days ?? [{ date, weekday: '', split: '', session: null }]).map((o) => (
              <option key={o.date} value={o.date}>{o.date} {o.weekday ? t(`f.ops.weekday.${o.weekday}` as MessageKey) : ''}{o.split ? ` · ${t(`f.ops.split.${o.split}` as MessageKey)}` : ''}{o.session ? ' ·' : ''}</option>
            ))}
          </select>
        </label>
        <VisitSearchBox />
        <a href={briefingUrl(date)} target="_blank" rel="noopener" title={t('f.briefing.hint')} className="inline-flex h-9 items-center gap-2 rounded-lg border hairline px-3 text-sm hover:border-accent">
          <Printer aria-hidden className="size-4" /> {t('f.briefing.print')}
        </a>
      </header>

      <LivePanel />

      <div className="grid gap-4 lg:grid-cols-2">
        <TimesPanel />
        <AskPanel />
      </div>

      {overview.data && (
        <Panel title={t('f.ops.panel.days')} source="pack" csv={{ name: 'days', rows: overview.data.days.map((x) => ({ ...x })) }}>
          <DayStrip days={overview.data.days} selected={date} onPick={setDate} />
          <p className="mt-2 text-xs text-muted">{t('f.ops.days.hint')}</p>
        </Panel>
      )}

      {day.isPending ? (
        <div className="space-y-3" aria-label={t('f.ops.loading')}><div className="skeleton h-24" /><div className="skeleton h-64" /></div>
      ) : day.isError || !d ? (
        <p className="text-sm text-l2">{t('f.ops.error')}</p>
      ) : (
        <>
          {d.session && (
            <p className="flex items-center gap-2 text-sm text-muted"><Activity aria-hidden className="size-4" /> {d.session === 'Sunday' ? t('f.ops.sunday') : t('f.ops.holiday', { name: d.session })}</p>
          )}
          <Kpis day={d} />
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title={t('f.ops.panel.hours')} source={d.arrivals_by_hour.source} csv={{ name: `hours-${d.date}`, rows: d.arrivals_by_hour.items }}><HourBars items={d.arrivals_by_hour.items} peak={d.peak_hour.hour} /></Panel>
            <Panel title={t('f.ops.panel.levels')} source={d.level_mix.source} csv={{ name: `levels-${d.date}`, rows: countRows(d.level_mix.items) }}><LevelMix items={d.level_mix.items} /></Panel>
            <Panel title={t('f.ops.panel.departments')} source={d.department_load.source} csv={{ name: `departments-${d.date}`, rows: countRows(d.department_load.items) }}><BarList items={d.department_load.items} /></Panel>
            {overview.data && (
              <Panel title={t('f.ops.panel.heatmap')} source="pack" csv={{ name: 'weekday-hour', rows: overview.data.heatmap }}>
                <Heatmap cells={overview.data.heatmap} weekday={d.weekday} />
                <p className="mt-2 text-xs text-muted">{t('f.ops.heat.hint')}</p>
              </Panel>
            )}
            <Panel title={t('f.ops.panel.flags')} source={d.top_flags.source} csv={{ name: `flags-${d.date}`, rows: countRows(d.top_flags.items) }}><BarList items={d.top_flags.items} color="var(--color-l1)" empty={t('f.ops.noFlags')} /></Panel>
            <Panel title={t('f.ops.panel.languages')} source={d.language_mix.source} csv={{ name: `languages-${d.date}`, rows: countRows(d.language_mix.items, lang) }}><BarList items={d.language_mix.items} label={lang} color="var(--color-violet)" /></Panel>
            <Panel title={t('f.ops.panel.ages')} source={d.age_bands.source} csv={{ name: `ages-${d.date}`, rows: countRows(d.age_bands.items) }}><BarList items={d.age_bands.items} color="var(--color-l5)" /></Panel>
            <Panel title={t('f.ops.panel.modes')} source={d.arrival_modes.source} csv={{ name: `arrival-modes-${d.date}`, rows: countRows(d.arrival_modes.items, option) }}><BarList items={d.arrival_modes.items} label={option} color="var(--color-l4)" /></Panel>
            <FlowPanel date={d.date} />
            <TrendsPanel />
            <SummariesPanel />
          </div>
        </>
      )}
    </div>
  )
}

const LANG_KEYS: Record<string, true> = Object.fromEntries(
  ['en', 'hinglish', 'hi-deva', 'te-latn', 'ta-latn', 'bn-latn', 'mr-latn', 'unknown'].map((k) => [`f.ops.lang.${k}`, true]),
)
