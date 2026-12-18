/** F24 "Model" tab: each input's reference (holdout) vs live mix, PSI, a status chip and a plain line. */
import { Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { useMonitor, useMonitorFile, type MonitorResponse, type MonitorStat, type MonitorStatus } from '@/api/features/l3-monitor'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'

const CHIP: Record<MonitorStatus, string> = {
  ok: 'bg-l4/12 text-l4',
  watch: 'bg-l3/15 text-l3',
  drift: 'bg-l1/12 text-l1',
  too_few: 'border hairline text-muted',
}

export function StatusChip({ status }: { status: MonitorStatus }) {
  const t = useT()
  return <span data-status={status} className={cn('whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium', CHIP[status])}>{t(`f.monitor.status.${status}` as MessageKey)}</span>
}

const pct = (x: number | undefined) => `${Math.round((x ?? 0) * 100)}%`

function Paired({ s }: { s: MonitorStat }) {
  const t = useT()
  const keys = [...new Set([...Object.keys(s.reference), ...Object.keys(s.live)])]
  const shown = keys.sort((a, b) => Math.max(s.reference[b] ?? 0, s.live[b] ?? 0) - Math.max(s.reference[a] ?? 0, s.live[a] ?? 0)).slice(0, 8)
  const label = t(`f.monitor.stat.${s.key}` as MessageKey)
  return (
    <section aria-label={label} className="rounded-[14px] border hairline bg-surface/60 p-4" data-stat={s.key}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <h3 className="text-sm font-medium">{label}</h3>
        <span className="flex items-center gap-2">
          {s.psi != null && <span className="tabular text-[11px] text-muted">PSI {s.psi.toFixed(2)}</span>}
          <StatusChip status={s.status} />
        </span>
      </div>
      {s.line && s.top_category && (
        <p className="mb-2 text-xs text-l3">{t('f.monitor.shifted', { input: label, category: s.top_category, live: pct(s.live[s.top_category]), ref: pct(s.reference[s.top_category]) })}</p>
      )}
      <ul className="space-y-1">
        {shown.map((k) => (
          <li key={k} className="grid grid-cols-[6.5rem_1fr_2.6rem] items-center gap-2 text-[11px]">
            <span className="truncate text-muted" title={k}>{k}</span>
            <span className="space-y-0.5">
              <span className="block h-1.5 rounded-full bg-muted/40" style={{ width: pct(s.reference[k]) }} title={`${t('f.monitor.reference')} ${pct(s.reference[k])}`} />
              <span className="block h-1.5 rounded-full bg-accent" style={{ width: pct(s.live[k]) }} title={`${t('f.monitor.live')} ${pct(s.live[k])}`} />
            </span>
            <span className="tabular text-right">{pct(s.live[k])}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Report({ m }: { m: MonitorResponse }) {
  const t = useT()
  const ordered = [...m.stats].sort((a, b) => ['drift', 'watch', 'ok', 'too_few'].indexOf(a.status) - ['drift', 'watch', 'ok', 'too_few'].indexOf(b.status))
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-[14px] border hairline bg-surface/60 p-4 text-sm">
        <span className="flex items-center gap-2">{t('f.monitor.overall')} <StatusChip status={m.overall} /></span>
        <span className="tabular text-muted">{t('f.monitor.compared', { live: m.live_label, n: m.live_n, ref: m.reference_label, refN: m.reference_n })}</span>
        <span className="flex items-center gap-2">{t('f.monitor.abstain', { live: pct(m.abstain.live), ref: pct(m.abstain.reference) })} <StatusChip status={m.abstain.status} /></span>
      </div>
      {m.overall === 'too_few' && <p className="text-sm text-muted">{t('f.monitor.tooFew', { n: m.thresholds.min_live ?? 30 })}</p>}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{ordered.map((s) => <Paired key={s.key} s={s} />)}</div>
      <p className="text-xs text-muted">{t('f.monitor.legend', { watch: m.thresholds.psi_watch ?? 0.1, drift: m.thresholds.psi_drift ?? 0.25 })}</p>
    </div>
  )
}

export function ModelTab() {
  const t = useT()
  const live = useMonitor()
  const file = useMonitorFile()
  const [view, setView] = useState<'live' | 'file'>('live')
  const input = useRef<HTMLInputElement>(null)
  const shown = view === 'file' && file.data ? file.data : live.data
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div role="radiogroup" aria-label={t('f.monitor.source')} className="inline-flex rounded-lg border hairline p-0.5">
          {(['live', 'file'] as const).map((v) => (
            <button key={v} type="button" role="radio" aria-checked={view === v} disabled={v === 'file' && !file.data} onClick={() => setView(v)} className={cn('rounded-md px-3 py-1 text-sm disabled:opacity-40', view === v ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
              {t(`f.monitor.view.${v}`)}
            </button>
          ))}
        </div>
        <input ref={input} type="file" accept=".csv,text/csv" className="sr-only" aria-label={t('f.monitor.check')} onChange={(e) => { const f = e.target.files?.[0]; if (f) file.mutate(f, { onSuccess: () => setView('file') }); e.target.value = '' }} />
        <button type="button" onClick={() => input.current?.click()} className="inline-flex items-center gap-2 rounded-lg border hairline px-3 py-1.5 text-sm hover:border-accent">
          <Upload aria-hidden className="size-4" /> {file.isPending ? t('f.monitor.checking') : t('f.monitor.check')}
        </button>
        <span className="text-xs text-muted">{t('f.monitor.checkHint')}</span>
      </div>
      {file.isError && <p className="text-sm text-l2">{t('f.monitor.fileError')}</p>}
      {live.isError && view === 'live' ? <p className="text-sm text-l2">{t('f.monitor.error')}</p> : shown ? <Report m={shown} /> : <div className="skeleton h-64" />}
    </div>
  )
}
