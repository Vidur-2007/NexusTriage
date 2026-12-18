/**
 * F45 ops extras (L3): patient-flow Sankey for the selected pack day, measured call and consult times from
 * the live queue, week-by-week and month summaries. F51: search today's visits. Every table offers CSV.
 */
import { Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ResponsiveContainer, Sankey, Tooltip, type SankeyNodeProps } from 'recharts'
import { useFlow, useMeasuredTimes, useSummaries, useVisitSearch, type FlowNode, type PeriodSummary, type Spread } from '@/api/features/l3-opsextra'
import { useOverloadT } from '@/api/features/l3-overload'
import { LevelBadge } from '@/components/LevelBadge'
import type { LevelOrAbstain } from '@/api/types'
import { LEVELS, type LevelKey } from '@/design/levels'
import { useLabels } from '@/i18n/labels'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'
import { Panel } from './Panel'

/** A flow node's name in the reader's language: arrival mode, level or department. */
function useNodeLabel() {
  const { option, levelName, t } = useLabels()
  const { dept } = useOverloadT()
  return (n: FlowNode) =>
    n.stage === 'mode' ? option(n.name) : n.stage === 'level' ? (n.name === 'ABSTAIN' ? levelName('ABSTAIN') : `${t('level.n', { n: n.name })} · ${levelName(n.name)}`) : n.name === 'none' ? t('f.opsextra.flow.none') : dept(n.name)
}

const nodeColor = (n: FlowNode) => (n.stage === 'level' ? LEVELS[n.name as LevelKey]?.color ?? 'var(--color-muted)' : n.stage === 'mode' ? 'var(--color-track-strong)' : 'var(--color-accent)')

export function FlowPanel({ date }: { date: string }) {
  const t = useT()
  const label = useNodeLabel()
  const flow = useFlow(date)
  const f = flow.data
  const rows = f ? f.links.map((l) => ({ from_stage: f.nodes[l.source]?.stage, from: f.nodes[l.source]?.name, to_stage: f.nodes[l.target]?.stage, to: f.nodes[l.target]?.name, visits: l.value })) : []

  const Node = ({ x, y, width, height, payload }: SankeyNodeProps) => {
    const n = payload as unknown as FlowNode & { value: number }
    const right = n.stage !== 'department'
    return (
      <g>
        <rect x={x} y={y} width={width} height={height} rx={2} fill={nodeColor(n)} />
        <text x={right ? x + width + 6 : x - 6} y={y + height / 2} dy="0.35em" textAnchor={right ? 'start' : 'end'} fontSize={11} fill="var(--color-text)">
          {label(n)} <tspan fill="var(--color-muted)">{n.value}</tspan>
        </text>
      </g>
    )
  }

  return (
    <Panel title={t('f.opsextra.flow.title')} source="pipeline" className="lg:col-span-2" csv={{ name: `flow-${date}`, rows }}>
      <p className="mb-3 text-xs text-muted">{t('f.opsextra.flow.hint')}</p>
      {flow.isError ? (
        <p className="text-sm text-l2">{t('f.opsextra.error')}</p>
      ) : !f ? (
        <div className="skeleton h-80" />
      ) : (
        <div className="h-96" role="img" aria-label={t('f.opsextra.flow.aria', { n: f.total })}>
          <ResponsiveContainer>
            <Sankey
              data={{ nodes: f.nodes.map((n) => ({ ...n })), links: f.links.map((l) => ({ ...l })) }}
              node={Node}
              nodePadding={14}
              nodeWidth={10}
              margin={{ top: 8, right: 170, bottom: 8, left: 8 }}
              link={{ stroke: 'var(--color-accent)', strokeOpacity: 0.18 }}
              iterations={64}
            >
              <Tooltip contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', borderRadius: 8, fontSize: 11 }} />
            </Sankey>
          </ResponsiveContainer>
        </div>
      )}
    </Panel>
  )
}

const fmt = (v: number | null) => (v == null ? '—' : v.toFixed(1))

function SpreadTile({ label, s }: { label: string; s: Spread }) {
  const t = useT()
  return (
    <div className="rounded-xl border hairline p-3">
      <p className="text-xs text-muted">{label}</p>
      <p className="tabular mt-1 font-display text-xl font-semibold">{s.median == null ? '—' : t('f.opsextra.min', { n: fmt(s.median) })}</p>
      <p className="tabular text-xs text-muted">{t('f.opsextra.times.spread', { p90: fmt(s.p90), n: s.n })}</p>
    </div>
  )
}

const REASONS: Record<string, MessageKey> = {
  'nobody in the queue for this day': 'f.opsextra.times.noQueue',
  'no calls recorded yet': 'f.opsextra.times.noCalls',
}

export function TimesPanel() {
  const t = useT()
  const times = useMeasuredTimes()
  const d = times.data
  const unassigned = (r: string) => (r === 'unassigned' ? t('f.opsextra.times.unassigned') : r)
  return (
    <Panel title={t('f.opsextra.times.title')} source="queue" csv={{ name: `rooms-${d?.date ?? 'today'}`, rows: (d?.rooms ?? []).map((r) => ({ ...r })) }}>
      {times.isError ? (
        <p className="text-sm text-l2">{t('f.opsextra.error')}</p>
      ) : !d ? (
        <div className="skeleton h-32" />
      ) : !d.available ? (
        <p className="text-sm text-muted">{REASONS[d.reason] ? t(REASONS[d.reason]!) : d.reason} {t('f.opsextra.times.how')}</p>
      ) : (
        <>
          <div className="grid gap-2 sm:grid-cols-2">
            <SpreadTile label={t('f.opsextra.times.regCall')} s={d.registration_to_call} />
            <SpreadTile label={t('f.opsextra.times.callSeen')} s={d.call_to_seen} />
          </div>
          <table className="mt-4 w-full text-sm">
            <thead className="text-left text-xs text-muted">
              <tr>
                <th className="py-1.5 font-medium">{t('f.opsextra.times.room')}</th>
                <th className="py-1.5 text-right font-medium">{t('f.opsextra.times.called')}</th>
                <th className="py-1.5 text-right font-medium">{t('f.opsextra.times.consults')}</th>
                <th className="py-1.5 text-right font-medium">{t('f.opsextra.times.medianConsult')}</th>
              </tr>
            </thead>
            <tbody>
              {d.rooms.map((r) => (
                <tr key={r.room} className="tabular border-t hairline">
                  <td className="py-1.5">{unassigned(r.room)}</td>
                  <td className="py-1.5 text-right">{r.called}</td>
                  <td className="py-1.5 text-right">{r.consults}</td>
                  <td className="py-1.5 text-right">{r.median_consult_min == null ? '—' : t('f.opsextra.min', { n: fmt(r.median_consult_min) })}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-muted">{t('f.opsextra.times.note', { n: d.patients })}</p>
        </>
      )}
    </Panel>
  )
}

export function SummariesPanel() {
  const t = useT()
  const sums = useSummaries()
  const [tab, setTab] = useState<'weeks' | 'months'>('weeks')
  const rows: PeriodSummary[] = sums.data?.[tab] ?? []
  const wd = (d: string) => t(`f.ops.weekday.${new Date(`${d}T00:00:00`).toLocaleDateString('en-US', { weekday: 'short' })}` as MessageKey)
  return (
    <Panel title={t('f.opsextra.sum.title')} source="pack" className="lg:col-span-2" csv={{ name: `summary-${tab}`, rows: rows.map((r) => ({ ...r })) }}>
      <div className="mb-3 flex items-center gap-1" role="tablist">
        {(['weeks', 'months'] as const).map((k) => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn('h-7 rounded-full px-3 text-xs', tab === k ? 'bg-accent text-bg' : 'border hairline text-muted hover:text-text')}>
            {t(`f.opsextra.sum.${k}`)}
          </button>
        ))}
        <span className="ml-auto text-xs text-muted">{t('f.opsextra.sum.hint')}</span>
      </div>
      {sums.isError ? (
        <p className="text-sm text-l2">{t('f.opsextra.error')}</p>
      ) : !sums.data ? (
        <div className="skeleton h-40" />
      ) : (
        <div className="overflow-x-auto">
          <table className="tabular w-full min-w-[40rem] text-sm">
            <thead className="text-left text-xs text-muted">
              <tr>
                {(['period', 'days', 'arrivals', 'perDay', 'emergencies', 'abstains', 'busiest'] as const).map((c) => (
                  <th key={c} className={cn('py-1.5 font-medium', c !== 'period' && c !== 'busiest' && 'text-right')}>{t(`f.opsextra.sum.col.${c}`)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.period} className="border-t hairline">
                  <td className="py-1.5">{tab === 'weeks' ? t('f.opsextra.sum.weekOf', { date: r.start }) : r.period}</td>
                  <td className="py-1.5 text-right">{r.days}{r.partial && <span className="ml-1 text-xs text-muted" title={t('f.opsextra.sum.partialHint')}>{t('f.opsextra.sum.partial')}</span>}</td>
                  <td className="py-1.5 text-right">{r.arrivals.toLocaleString()}</td>
                  <td className="py-1.5 text-right">{r.mean_per_day.toFixed(1)}</td>
                  <td className="py-1.5 text-right">{r.emergencies}</td>
                  <td className="py-1.5 text-right">{r.abstains}</td>
                  <td className="py-1.5">{r.busiest_day} {wd(r.busiest_day)} · {r.busiest_arrivals}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}

const asLevel = (v: string): LevelOrAbstain | null => (v === 'ABSTAIN' ? 'ABSTAIN' : /^[1-5]$/.test(v) ? (Number(v) as LevelOrAbstain) : null)

/** F51: search today's visits by visit id, token number or complaint words; each hit opens the journey page. */
export function VisitSearchBox() {
  const t = useT()
  const { dept } = useOverloadT()
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  useEffect(() => {
    const id = setTimeout(() => setQ(text.trim()), 250)
    return () => clearTimeout(id)
  }, [text])
  const res = useVisitSearch(q)
  const d = q ? res.data : undefined
  return (
    <div className="relative w-full max-w-md">
      <label className="flex h-9 items-center gap-2 rounded-lg border hairline bg-surface px-3 text-sm focus-within:border-accent">
        <Search aria-hidden className="size-4 text-muted" />
        <span className="sr-only">{t('f.opsextra.search.label')}</span>
        <input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder={t('f.opsextra.search.placeholder')} className="w-full bg-transparent outline-none placeholder:text-muted" />
      </label>
      {d && (
        <div className="absolute z-20 mt-1 w-full rounded-xl border hairline bg-surface p-2 shadow-lg" role="region" aria-label={t('f.opsextra.search.results')}>
          <p className="px-2 pb-1 text-xs text-muted">{t('f.opsextra.search.count', { n: d.total, date: d.date })}</p>
          <ul className="max-h-80 overflow-auto">
            {d.hits.map((h) => {
              const lvl = asLevel(h.level)
              return (
                <li key={h.visit_id}>
                  <Link to={h.href} className="flex items-start gap-2 rounded-lg px-2 py-1.5 hover:bg-track">
                    {lvl != null && <LevelBadge level={lvl} size="sm" />}
                    <span className="min-w-0 flex-1">
                      <span className="tabular block text-sm">{h.token_no != null && <b className="mr-1">#{h.token_no}</b>}{h.visit_id} · <span className="text-muted">{h.arrival_ts.slice(11, 16)} · {dept(h.department)}</span></span>
                      <span className="block truncate text-xs text-muted">{h.complaint || '—'}</span>
                    </span>
                    <span className="flex gap-1">{h.matched.map((m) => <span key={m} className="rounded-full bg-accent/12 px-1.5 text-[10px] text-accent">{t(`f.opsextra.search.by.${m}`)}</span>)}</span>
                  </Link>
                </li>
              )
            })}
          </ul>
          {d.total === 0 && <p className="px-2 py-1 text-sm text-muted">{t('f.opsextra.search.none')}</p>}
        </div>
      )}
    </div>
  )
}
