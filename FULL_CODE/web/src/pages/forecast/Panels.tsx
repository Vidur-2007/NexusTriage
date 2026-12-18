/** The forecast page's panels: day forecast, accuracy, remaining capacity, staffing recommendation. */
import { Bar, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Capacity, DayForecast, Evaluation, Recommendation } from '@/api/features/l3-forecast'
import { useOverloadT } from '@/api/features/l3-overload'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { BarList } from '../ops/charts'
import { useRosterLabel } from '../twin/format'

const pct = (v: number | null) => (v == null ? '—' : `${(v * 100).toFixed(1)}%`)
const hh = (h: number) => `${String(h).padStart(2, '0')}:00`
const counts = (o: Record<string, number>) => {
  const total = Object.values(o).reduce((a, b) => a + b, 0) || 1
  return Object.entries(o).map(([key, count]) => ({ key, count: Math.round(count), share: count / total }))
}

export function DayPanel({ f }: { f: DayForecast }) {
  const t = useT()
  const { dept } = useOverloadT()
  const actual = new Map((f.actual_hours ?? []).map((h) => [h.hour, h.value]))
  const data = f.hours.map((h) => ({ hour: hh(h.hour), forecast: h.value, actual: actual.get(h.hour) ?? null }))
  const axis = { tick: { fontSize: 11, fill: 'var(--color-muted)' }, stroke: 'var(--color-hairline)' }
  return (
    <div className="space-y-4">
      <p className="text-base" data-forecast-line>
        {t('f.forecast.dayLine', { total: Math.round(f.total), em: Math.round(f.emergencies), share: pct(f.emergency_share), profile: t(`f.ops.weekday.${f.profile}` as 'f.ops.weekday.Mon') })}
        {f.session && ` ${t('f.forecast.reduced', { name: f.session })}`}
        {f.actual_total != null && ` ${t('f.forecast.actual', { n: f.actual_total })}`}
      </p>
      <div className="h-52">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: -12 }}>
            <XAxis dataKey="hour" {...axis} />
            <YAxis {...axis} allowDecimals={false} />
            <Tooltip cursor={{ fill: 'var(--color-track)' }} contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', fontSize: 12 }} />
            <Bar dataKey="forecast" name={t('f.forecast.forecast')} fill="var(--color-accent)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
            {f.actual_hours && <Line dataKey="actual" name={t('f.forecast.actualName')} stroke="var(--color-l2)" strokeWidth={2} dot isAnimationActive={false} />}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <p className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{t('f.forecast.departments')}</p>
          <BarList items={counts(f.departments)} label={dept} />
        </div>
        <div>
          <p className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{t('f.forecast.ages')}</p>
          <BarList items={counts(f.age_groups)} color="var(--color-l5)" />
        </div>
      </div>
    </div>
  )
}

export function AccuracyPanel({ e }: { e: Evaluation }) {
  const t = useT()
  const better = e.last_week_mape != null && e.profile_mape < e.last_week_mape
  return (
    <div className="space-y-3">
      <p className="text-sm" data-mape>{t('f.forecast.mapeLine', { profile: pct(e.profile_mape), last: pct(e.last_week_mape), holdout: e.holdout })} {better ? t('f.forecast.better') : t('f.forecast.notBetter')}</p>
      <div className="overflow-x-auto">
        <table className="tabular w-full text-sm" aria-label={t('f.forecast.byDay')}>
          <thead className="text-left text-xs text-muted">
            <tr>
              <th className="py-1 pr-2 font-medium">{t('f.forecast.day')}</th>
              <th className="px-2 py-1 font-medium">{t('f.forecast.actualName')}</th>
              <th className="px-2 py-1 font-medium">{t('f.forecast.forecast')}</th>
              <th className="px-2 py-1 font-medium">{t('f.forecast.lastWeek')}</th>
              <th className="px-2 py-1 font-medium">{t('f.forecast.errProfile')}</th>
              <th className="px-2 py-1 font-medium">{t('f.forecast.errLast')}</th>
            </tr>
          </thead>
          <tbody>
            {e.days.map((d) => (
              <tr key={d.date} className="border-t hairline">
                <td className="py-1 pr-2">{d.date.slice(5)} {t(`f.ops.weekday.${d.weekday}` as 'f.ops.weekday.Mon')}</td>
                <td className="px-2 py-1">{d.actual}</td>
                <td className="px-2 py-1">{Math.round(d.profile)}</td>
                <td className="px-2 py-1">{d.last_week ?? '—'}</td>
                <td className={cn('px-2 py-1', d.last_week_ape != null && d.profile_ape <= d.last_week_ape && 'text-accent')}>{pct(d.profile_ape)}</td>
                <td className="px-2 py-1">{pct(d.last_week_ape)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <table className="tabular w-full text-sm" aria-label={t('f.forecast.byHour')}>
        <thead className="text-left text-xs text-muted">
          <tr><th className="py-1 pr-2 font-medium">{t('f.forecast.hour')}</th>{e.hours.map((h) => <th key={h.hour} className="px-2 py-1 font-medium">{hh(h.hour)}</th>)}</tr>
        </thead>
        <tbody>
          <tr className="border-t hairline"><td className="py-1 pr-2 text-muted">{t('f.forecast.errProfile')}</td>{e.hours.map((h) => <td key={h.hour} className="px-2 py-1">{pct(h.profile_mape)}</td>)}</tr>
          <tr className="border-t hairline"><td className="py-1 pr-2 text-muted">{t('f.forecast.errLast')}</td>{e.hours.map((h) => <td key={h.hour} className="px-2 py-1">{pct(h.last_week_mape)}</td>)}</tr>
        </tbody>
      </table>
      <p className="text-xs text-muted">{t('f.forecast.mapeHint', { train: e.train })}</p>
    </div>
  )
}

export function CapacityPanel({ c }: { c: Capacity }) {
  const t = useT()
  const late = c.minutes_after_close > 0
  const pctBeds = Math.min(100, (c.casualty_occupied / Math.max(1, c.casualty_beds)) * 100)
  return (
    <div className="space-y-3">
      <p className={cn('text-base font-medium', late && 'text-l3')} data-clears={c.clears_at}>
        {late
          ? t('f.forecast.clearsLate', { at: c.clears_at, min: Math.round(c.minutes_after_close) })
          : c.closed
            ? t('f.forecast.closedEmpty', { close: c.close })
            : t('f.forecast.clearsOnTime', { close: c.close })}
      </p>
      <p className="text-sm text-muted">
        {t('f.forecast.capacityDetail', { now: c.now, waiting: c.waiting, queued: Math.round(c.queued_work_min), arrivals: Math.round(c.expected_arrivals), work: Math.round(c.expected_work_min), left: Math.round(c.doctor_min_left), doctors: c.doctors, consult: c.mean_consult_min.toFixed(2) })}
      </p>
      <div className="flex items-center gap-3 text-sm">
        <span>{t('f.forecast.beds', { used: c.casualty_occupied, beds: c.casualty_beds })}</span>
        <span className="h-2 w-40 rounded-full bg-track"><span className="block h-full rounded-full bg-l2" style={{ width: `${pctBeds}%` }} /></span>
        <SimulatedTag tooltip={t('f.forecast.bedsHint')} />
      </div>
    </div>
  )
}

export function StaffingPanel({ items }: { items: Recommendation[] }) {
  const t = useT()
  const label = useRosterLabel()
  return (
    <div className="space-y-3">
      <ul className="space-y-1.5">
        {items.map((r) => (
          <li key={r.weekday} className="grid grid-cols-[6rem_1fr] gap-2 text-sm" data-weekday={r.weekday}>
            <span className="font-medium">{t(`f.ops.weekday.${r.weekday}` as 'f.ops.weekday.Mon')}</span>
            <span>
              {r.best ? label(r.best) : t('f.forecast.noRoster')}
              <span className="ml-2 text-xs text-muted">
                {r.best ? t('f.forecast.recDetail', { hours: r.best.doctor_hours.toFixed(1), all: Math.round(r.best.all_p90), briefAll: Math.round(r.brief.all_p90), n: Math.round(r.forecast_total), day: r.based_on.slice(5) }) : ''}
              </span>
            </span>
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted">{t('f.forecast.staffingHint')}</p>
    </div>
  )
}
