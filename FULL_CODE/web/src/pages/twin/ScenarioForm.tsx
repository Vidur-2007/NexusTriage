/** The scenario form: every control changes the simulated day, nothing touches the real queue. */
import { Plus, X } from 'lucide-react'
import type { Scenario } from '@/api/features/l3-twin'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'

const input = 'h-8 rounded-md border hairline bg-surface px-2 text-sm tabular'

export function Seg<V extends string | number>({ label, options, value, onChange, format }: { label: string; options: readonly V[]; value: V; onChange: (v: V) => void; format?: (v: V) => string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-lg border hairline p-0.5">
      {options.map((o) => (
        <button key={String(o)} type="button" role="radio" aria-checked={o === value} onClick={() => onChange(o)} className={cn('tabular rounded-md px-2.5 py-1 text-sm', o === value ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
          {format ? format(o) : String(o)}
        </button>
      ))}
    </div>
  )
}

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1.5 sm:grid-cols-[10rem_1fr] sm:items-center">
      <span className="text-xs font-medium text-muted" title={hint}>{label}</span>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  )
}

function Slider({ label, value, min, max, step, onChange, format }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void; format: (v: number) => string }) {
  return (
    <>
      <input type="range" aria-label={label} min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-40 accent-[var(--color-accent)]" />
      <span className="tabular w-14 text-sm">{format(value)}</span>
    </>
  )
}

export function ScenarioForm({ value, onChange, days }: { value: Scenario; onChange: (s: Scenario) => void; days: { date: string; weekday: string }[] }) {
  const t = useT()
  const set = <K extends keyof Scenario>(k: K, v: Scenario[K]) => onChange({ ...value, [k]: v })
  const x = (v: number) => `×${v.toFixed(1)}`
  return (
    <div className="space-y-3">
      <Row label={t('f.twin.name')}>
        <input value={value.name} maxLength={80} onChange={(e) => set('name', e.target.value)} placeholder={t('f.twin.namePh')} aria-label={t('f.twin.name')} className={cn(input, 'w-64')} />
      </Row>
      <Row label={t('f.twin.day')}>
        <select value={value.date} onChange={(e) => set('date', e.target.value)} aria-label={t('f.twin.day')} className={input}>
          {(days.length ? days : [{ date: value.date, weekday: '' }]).map((d) => (
            <option key={d.date} value={d.date}>{d.date} {d.weekday ? t(`f.ops.weekday.${d.weekday}` as MessageKey) : ''}</option>
          ))}
        </select>
      </Row>
      <Row label={t('f.twin.policy')}>
        <Seg label={t('f.twin.policy')} options={['fcfs', 'nexus'] as const} value={value.policy} onChange={(v) => set('policy', v)} format={(v) => t(`f.twin.policy.${v}`)} />
      </Row>
      <Row label={t('f.twin.doctors')} hint={t('f.twin.doctorsHint')}>
        <Seg label={t('f.twin.doctors')} options={[1, 2, 3, 4, 5, 6] as const} value={value.doctors as 1} onChange={(v) => set('doctors', v)} />
      </Row>
      <Row label={t('f.twin.roster')} hint={t('f.twin.rosterHint')}>
        {value.roster.map((b, i) => (
          <span key={i} className="inline-flex items-center gap-1 rounded-lg border hairline px-1.5 py-1 text-sm">
            <input type="time" aria-label={t('f.twin.from')} value={b.start} step={900} onChange={(e) => set('roster', value.roster.map((r, j) => (j === i ? { ...r, start: e.target.value } : r)))} className={cn(input, 'h-7')} />
            –
            <input type="time" aria-label={t('f.twin.to')} value={b.end} step={900} onChange={(e) => set('roster', value.roster.map((r, j) => (j === i ? { ...r, end: e.target.value } : r)))} className={cn(input, 'h-7')} />
            <input type="number" aria-label={t('f.twin.doctors')} min={0} max={8} value={b.doctors} onChange={(e) => set('roster', value.roster.map((r, j) => (j === i ? { ...r, doctors: Number(e.target.value) } : r)))} className={cn(input, 'h-7 w-14')} />
            <button type="button" aria-label={t('f.twin.remove')} onClick={() => set('roster', value.roster.filter((_, j) => j !== i))} className="text-muted hover:text-text"><X className="size-4" /></button>
          </span>
        ))}
        {value.roster.length < 4 && (
          <button type="button" onClick={() => set('roster', [...value.roster, { start: '09:00', end: '11:00', doctors: value.doctors + 1 }])} className="inline-flex items-center gap-1 rounded-lg border hairline px-2 py-1 text-xs hover:border-accent">
            <Plus aria-hidden className="size-3.5" /> {t('f.twin.addBlock')}
          </button>
        )}
      </Row>
      <Row label={t('f.twin.break')} hint={t('f.twin.breakHint')}>
        <label className="flex items-center gap-1.5 text-sm">
          <input type="checkbox" checked={value.break_window !== null} onChange={(e) => set('break_window', e.target.checked ? { start: '11:30', minutes: 30, doctors_off: 1 } : null)} /> {t('f.twin.on')}
        </label>
        {value.break_window && (
          <>
            <input type="time" aria-label={t('f.twin.from')} value={value.break_window.start} step={900} onChange={(e) => set('break_window', { ...value.break_window!, start: e.target.value })} className={input} />
            <input type="number" aria-label={t('f.twin.minutes')} min={5} max={120} step={5} value={value.break_window.minutes} onChange={(e) => set('break_window', { ...value.break_window!, minutes: Number(e.target.value) })} className={cn(input, 'w-16')} />
            <span className="text-xs text-muted">{t('f.twin.minOff', { n: value.break_window.doctors_off })}</span>
          </>
        )}
      </Row>
      <Row label={t('f.twin.arrivals')} hint={t('f.twin.arrivalsHint')}>
        <Slider label={t('f.twin.arrivals')} value={value.arrival_multiplier} min={0.5} max={2} step={0.1} onChange={(v) => set('arrival_multiplier', v)} format={x} />
        <label className="flex items-center gap-1 text-xs text-muted">{t('f.twin.seed')}<input type="number" min={0} value={value.seed} onChange={(e) => set('seed', Number(e.target.value))} className={cn(input, 'w-20')} /></label>
      </Row>
      <Row label={t('f.twin.surge')} hint={t('f.twin.surgeHint')}>
        <label className="flex items-center gap-1.5 text-sm">
          <input type="checkbox" checked={value.surge !== null} onChange={(e) => set('surge', e.target.checked ? { at: '10:00', n: 20 } : null)} /> {t('f.twin.on')}
        </label>
        {value.surge && (
          <>
            <input type="time" aria-label={t('f.twin.surgeAt')} value={value.surge.at} step={900} onChange={(e) => set('surge', { ...value.surge!, at: e.target.value })} className={input} />
            <input type="number" aria-label={t('f.twin.surgeN')} min={1} max={80} value={value.surge.n} onChange={(e) => set('surge', { ...value.surge!, n: Number(e.target.value) })} className={cn(input, 'w-16')} />
            <span className="text-xs text-muted">{t('f.twin.surgeUnit')}</span>
          </>
        )}
      </Row>
      <Row label={t('f.twin.consult')} hint={t('f.twin.consultHint')}>
        <Slider label={t('f.twin.consult')} value={value.consult_multiplier} min={0.5} max={2} step={0.1} onChange={(v) => set('consult_multiplier', v)} format={x} />
      </Row>
      <Row label={t('f.twin.shift')} hint={t('f.twin.shiftHint')}>
        <Seg label={t('f.twin.shift')} options={[-30, -15, 0, 15, 30, 60] as const} value={value.open_shift_min as 0} onChange={(v) => set('open_shift_min', v)} format={(v) => (v > 0 ? `+${v}` : String(v))} />
        <span className="text-xs text-muted">{t('f.twin.min')}</span>
      </Row>
      <Row label={t('f.twin.nurses')} hint={t('f.twin.nursesHint')}>
        <Seg label={t('f.twin.nurses')} options={[0, 1, 2] as const} value={value.nurses as 0} onChange={(v) => set('nurses', v)} format={(v) => (v === 0 ? t('f.twin.noDesk') : String(v))} />
      </Row>
      <Row label={t('f.twin.aging')} hint={t('f.twin.agingHint')}>
        <label className="flex items-center gap-1.5 text-sm">
          <input type="checkbox" checked={value.aging === true} onChange={(e) => set('aging', e.target.checked ? true : null)} /> {t('f.twin.on')}
        </label>
      </Row>
    </div>
  )
}
