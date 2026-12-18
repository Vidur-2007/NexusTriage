import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Count, DayTotal, OpsOverview } from '@/api/features/l3-ops'
import { LEVELS, type LevelKey } from '@/design/levels'
import { useLabels } from '@/i18n/labels'
import { cn } from '@/lib/cn'
import { hh } from './format'
import { useOpsT, type OpsKey } from './useOpsT'

const axis = { fill: 'var(--color-muted)', fontSize: 10 }
const tooltip = { background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', borderRadius: 8, fontSize: 11 }

export function HourBars({ items, peak }: { items: Array<{ hour: number; count: number }>; peak: number | null }) {
  return (
    <div className="h-48" role="img" aria-label={items.map((i) => `${hh(i.hour)} ${i.count}`).join(', ')}>
      <ResponsiveContainer>
        <BarChart data={items} margin={{ top: 4, right: 4, left: -20, bottom: 0 }}>
          <CartesianGrid stroke="var(--color-hairline)" vertical={false} />
          <XAxis dataKey="hour" tickFormatter={hh} tick={axis} tickLine={false} axisLine={false} />
          <YAxis tick={axis} tickLine={false} axisLine={false} allowDecimals={false} />
          <Tooltip contentStyle={tooltip} labelFormatter={(h) => hh(Number(h))} cursor={{ fill: 'var(--color-track)' }} />
          <Bar dataKey="count" radius={[4, 4, 0, 0]} isAnimationActive={false}>
            {items.map((i) => <Cell key={i.hour} fill={i.hour === peak ? 'var(--color-accent)' : 'var(--color-track-strong)'} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

/** Stacked level bar plus a legend list, in triage order (1, 2, nurse now, 3, 4, 5). */
export function LevelMix({ items }: { items: Count[] }) {
  const { levelName, t } = useLabels()
  const label = (k: string) => (k === 'ABSTAIN' ? levelName('ABSTAIN') : `${t('level.n', { n: k })} · ${levelName(k)}`)
  return (
    <div>
      <div className="flex h-6 overflow-hidden rounded-full" role="img" aria-label={items.map((i) => `${label(i.key)} ${i.count}`).join(', ')}>
        {items.map((i) => <div key={i.key} style={{ width: `${i.share * 100}%`, backgroundColor: LEVELS[i.key as LevelKey].color }} />)}
      </div>
      <ul className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
        {items.map((i) => (
          <li key={i.key} className="flex items-center gap-2">
            <span className="size-2.5 shrink-0 rounded-full" style={{ backgroundColor: LEVELS[i.key as LevelKey].color }} />
            <span className="flex-1">{label(i.key)}</span>
            <span className="tabular">{i.count}</span>
            <span className="tabular w-12 text-right text-muted">{(i.share * 100).toFixed(0)}%</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Horizontal bars for a ranked list (departments, flags, languages, age bands, arrival modes). */
export function BarList({ items, label = (k) => k, color = 'var(--color-accent)', empty }: { items: Count[]; label?: (key: string) => string; color?: string; empty?: string }) {
  if (!items.length) return <p className="text-sm text-muted">{empty}</p>
  const max = Math.max(...items.map((i) => i.count))
  return (
    <ul className="space-y-2">
      {items.map((i) => (
        <li key={i.key}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span className="truncate">{label(i.key)}</span>
            <span className="tabular shrink-0">{i.count} <span className="text-muted">· {(i.share * 100).toFixed(0)}%</span></span>
          </div>
          <div className="mt-1 h-1.5 rounded-full bg-track"><div className="h-full rounded-full" style={{ width: `${(i.count / max) * 100}%`, backgroundColor: color }} /></div>
        </li>
      ))}
    </ul>
  )
}

/** Weekday x hour mean arrivals; the given weekday's row is outlined. */
export function Heatmap({ cells, weekday }: { cells: OpsOverview['heatmap']; weekday: string }) {
  const t = useOpsT()
  const hours = [...new Set(cells.map((c) => c.hour))].sort((a, b) => a - b)
  const days = [...new Set(cells.map((c) => c.weekday))]
  const max = Math.max(1, ...cells.map((c) => c.mean_arrivals))
  const at = (d: string, h: number) => cells.find((c) => c.weekday === d && c.hour === h)?.mean_arrivals ?? 0
  return (
    <table className="tabular w-full border-separate border-spacing-1 text-[11px]">
      <thead>
        <tr><th />{hours.map((h) => <th key={h} className="font-normal text-muted">{hh(h)}</th>)}</tr>
      </thead>
      <tbody>
        {days.map((d) => (
          <tr key={d} data-current={d === weekday || undefined}>
            <th scope="row" className={cn('pr-1 text-left font-normal', d === weekday ? 'text-text' : 'text-muted')}>{t(`f.ops.weekday.${d}` as OpsKey)}</th>
            {hours.map((h) => {
              const v = at(d, h)
              return (
                <td key={h} title={`${d} ${hh(h)}: ${v}`} className={cn('h-7 rounded-md text-center', d === weekday && 'ring-1 ring-accent/60')} style={{ backgroundColor: `color-mix(in oklab, var(--color-accent) ${Math.round((v / max) * 85)}%, transparent)` }}>
                  <span className={v / max > 0.55 ? 'text-bg' : 'text-muted'}>{Math.round(v)}</span>
                </td>
              )
            })}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Every pack day as a bar (arrivals); click to open it. Reduced sessions are lighter. */
export function DayStrip({ days, selected, onPick }: { days: DayTotal[]; selected: string; onPick: (date: string) => void }) {
  const max = Math.max(1, ...days.map((d) => d.arrivals))
  return (
    <div className="flex h-24 items-end gap-[3px]" role="listbox" aria-label="Days">
      {days.map((d) => (
        <button
          key={d.date}
          type="button"
          role="option"
          aria-selected={d.date === selected}
          aria-label={`${d.date} ${d.weekday}: ${d.arrivals}`}
          title={`${d.date} (${d.weekday}${d.session ? `, ${d.session}` : ''}) · ${d.arrivals} · ${d.split}`}
          onClick={() => onPick(d.date)}
          className={cn('min-w-0 flex-1 rounded-t-sm transition-colors', d.date === selected ? 'bg-accent' : d.session ? 'bg-track-strong/60 hover:bg-text/30' : 'bg-track-strong hover:bg-text/40')}
          style={{ height: `${(d.arrivals / max) * 100}%` }}
        />
      ))}
    </div>
  )
}
