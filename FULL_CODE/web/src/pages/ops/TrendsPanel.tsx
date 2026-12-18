/** F20 small multiples: rate per 100 arrivals per series, the band (baseline → threshold), spike days. */
import { Area, ComposedChart, Line, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from 'recharts'
import { useState } from 'react'
import { useTrends, type TrendSeries } from '@/api/features/l3-trends'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'
import { Panel } from './Panel'

const day = (date: string) => date.slice(8, 10) + '/' + date.slice(5, 7)

function Multiple({ s, simulated }: { s: TrendSeries; simulated: boolean }) {
  const t = useT()
  const data = s.points.map((p) => ({
    date: p.date,
    rate: p.rate,
    band: p.baseline != null && p.threshold != null ? [p.baseline, p.threshold] : null,
    spike: p.spike ? p.rate : null,
    reduced: p.reduced_session ? p.rate : null,
    synthetic: p.synthetic,
  }))
  const name = t(`f.trends.series.${s.key}` as MessageKey)
  return (
    <figure className={cn('rounded-lg border hairline p-3', s.spike_days.length && 'border-l2/40')} data-series={s.key}>
      <figcaption className="flex items-center justify-between gap-2 text-xs">
        <span className="font-medium">{name}</span>
        <span className="flex items-center gap-1.5">
          {simulated && <SimulatedTag tooltip={t('f.trends.simHint')} />}
          <span className={cn('tabular', s.spike_days.length ? 'text-l2' : 'text-muted')}>
            {s.spike_days.length ? t('f.trends.spikes', { n: s.spike_days.length }) : t('f.trends.none')}
          </span>
        </span>
      </figcaption>
      <div className="mt-1 h-28" role="img" aria-label={`${name}: ${s.spike_days.length ? t('f.trends.spikeDays', { days: s.spike_days.join(', ') }) : t('f.trends.none')}`}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: -18 }}>
            <XAxis dataKey="date" tickFormatter={day} tick={{ fontSize: 9, fill: 'var(--color-muted)' }} interval={6} tickLine={false} axisLine={false} />
            <YAxis tick={{ fontSize: 9, fill: 'var(--color-muted)' }} tickLine={false} axisLine={false} width={40} />
            <Tooltip
              contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-track-strong)', fontSize: 11 }}
              formatter={(v, k) => (k === 'band' && Array.isArray(v) ? `${Number(v[0]).toFixed(2)} – ${Number(v[1]).toFixed(2)}` : Number(v).toFixed(2))}
              labelFormatter={(d) => String(d)}
            />
            <Area dataKey="band" name={t('f.trends.band')} stroke="none" fill="var(--color-accent)" fillOpacity={0.12} isAnimationActive={false} connectNulls={false} />
            <Line dataKey="rate" name={t('f.trends.rate')} stroke="var(--color-text)" strokeWidth={1.4} dot={false} isAnimationActive={false} />
            <Scatter dataKey="reduced" name={t('f.trends.reduced')} fill="var(--color-muted)" isAnimationActive={false} />
            <Scatter dataKey="spike" name={t('f.trends.spike')} fill="var(--color-l2)" isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </figure>
  )
}

export function TrendsPanel() {
  const t = useT()
  const [simulate, setSimulate] = useState(false)
  const trends = useTrends(simulate)
  const d = trends.data
  const name = (key: string) => t(`f.trends.series.${key}` as MessageKey)
  // Real spikes: series other than the simulated one, or the simulated one on days without synthetic visits.
  const realSpikes = d?.series.filter((s) => s.points.some((p) => p.spike && p.synthetic === 0)) ?? []
  const simSpikes = d?.simulated ? d.series.filter((s) => s.key === d.simulated_series && s.points.some((p) => p.spike && p.synthetic > 0)) : []
  return (
    <Panel title={t('f.trends.title')} source="pipeline" className="lg:col-span-2" tags={d?.simulated ? <SimulatedTag tooltip={t('f.trends.simHint')} /> : undefined} csv={{ name: d?.simulated ? 'trends-simulated' : 'trends', rows: (d?.series ?? []).flatMap((s) => s.points.map((p) => ({ series: s.key, ...p }))) }}>
      <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-3xl space-y-1 text-sm">
          {d && (realSpikes.length === 0 ? (
            <p className="font-medium">{t('f.trends.noSpike')}</p>
          ) : (
            <>
              <p className="font-medium" data-alert>{t('f.trends.alert', { series: realSpikes.map((s) => name(s.key)).join(', ') })}</p>
              <p className="text-xs text-muted">{t('f.trends.honest')}</p>
            </>
          ))}
          {simSpikes.length > 0 && (
            <p className="flex items-center gap-2 font-medium text-l2" data-alert="simulated">
              {t('f.trends.alertSim', { series: simSpikes.map((s) => name(s.key)).join(', ') })} <SimulatedTag tooltip={t('f.trends.simHint')} />
            </p>
          )}
          <p className="text-xs text-muted">{d?.spike_rule}</p>
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-sm">
          <input type="checkbox" checked={simulate} onChange={(e) => setSimulate(e.target.checked)} className="size-4 accent-[var(--color-violet)]" />
          {t('f.trends.simulate')}
        </label>
      </div>
      {trends.isError ? (
        <p className="text-sm text-l2">{t('f.trends.error')}</p>
      ) : !d ? (
        <div className="skeleton h-40" />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {d.series.map((s) => <Multiple key={s.key} s={s} simulated={d.simulated_series === s.key} />)}
        </div>
      )}
      <p className="mt-2 text-xs text-muted">{t('f.trends.legend')}</p>
    </Panel>
  )
}
