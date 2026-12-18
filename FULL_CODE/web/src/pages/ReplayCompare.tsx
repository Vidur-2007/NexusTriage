/**
 * F23 full-day side-by-side replay (L3): the same day under first-come-first-served and Nexus priority,
 * animated from one timeline. One animation loop draws both canvases every frame; React only refreshes
 * the counters and the scrubber a few times a second. Reduced motion: time moves in one-second steps.
 */
import { Pause, Play, RotateCcw } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useOpsOverview } from '@/api/features/l3-ops'
import { useReplayDay } from '@/api/features/l3-replay'
import { BRIEF_DOCTORS, DOCTOR_COUNTS } from '@/api/features/l3-staffing'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'
import { useMotionLevel } from '@/lib/useMotionLevel'
import { clockOf, dayEnd } from './replay/counters'
import { ReplayPanel, type PanelHandle } from './replay/ReplayPanel'

const SPEEDS = [60, 120, 300] as const
const DEFAULT_DATE = '2026-08-10' // the busiest pack day (1,165 arrivals)
const UI_EVERY_MS = 120

function Segmented<V extends number>({ label, options, value, onChange, format }: { label: string; options: readonly V[]; value: V; onChange: (v: V) => void; format: (v: V) => string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-lg border hairline p-0.5">
      {options.map((o) => (
        <button key={o} type="button" role="radio" aria-checked={o === value} onClick={() => onChange(o)} className={cn('tabular rounded-md px-2.5 py-1 text-sm', o === value ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
          {format(o)}
        </button>
      ))}
    </div>
  )
}

export function Component() {
  const t = useT()
  const motion = useMotionLevel('work')
  const [date, setDate] = useState(DEFAULT_DATE)
  const [doctors, setDoctors] = useState<number>(BRIEF_DOCTORS)
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(120)
  const [playing, setPlaying] = useState(false)
  const [now, setNow] = useState(0)
  const nowRef = useRef(0)
  const fcfsRef = useRef<PanelHandle>(null)
  const nexusRef = useRef<PanelHandle>(null)
  const overview = useOpsOverview()
  const day = useReplayDay(date, doctors)
  const data = day.data
  const end = useMemo(() => (data ? Math.max(dayEnd(data.fcfs), dayEnd(data.nexus)) : 60), [data])

  const paint = useCallback((m: number) => {
    fcfsRef.current?.draw(m)
    nexusRef.current?.draw(m)
  }, [])
  const seek = useCallback((m: number) => {
    nowRef.current = m
    setNow(m)
    paint(m)
  }, [paint])

  useEffect(() => paint(nowRef.current), [data, paint, now])

  useEffect(() => {
    if (!playing) return
    const perSecond = speed / 60 // OPD minutes per wall second
    if (motion === 'reduced') {
      const id = setInterval(() => {
        const m = Math.min(end, nowRef.current + perSecond)
        seek(m)
        if (m >= end) setPlaying(false)
      }, 1000)
      return () => clearInterval(id)
    }
    let raf = 0
    let last = performance.now()
    let lastUi = last
    const tick = (ts: number) => {
      const m = Math.min(end, nowRef.current + ((ts - last) / 1000) * perSecond)
      last = ts
      nowRef.current = m
      paint(m)
      if (ts - lastUi > UI_EVERY_MS || m >= end) {
        lastUi = ts
        setNow(m)
      }
      if (m >= end) setPlaying(false)
      else raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing, speed, end, motion, paint, seek])

  const toggle = () => {
    if (!playing && nowRef.current >= end) seek(0)
    setPlaying((p) => !p)
  }
  const whatIf = doctors !== BRIEF_DOCTORS
  const days = overview.data?.days ?? [{ date, weekday: '', arrivals: 0 }]

  return (
    <div className="mx-auto max-w-[1440px] space-y-5">
      <header className="flex flex-wrap items-end gap-4">
        <div className="mr-auto">
          <h1 className="font-display text-3xl font-semibold tracking-tight">{t('f.replay.title')}</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted">{t('f.replay.subtitle')}</p>
        </div>
        <label className="text-xs font-medium text-muted">
          {t('f.replay.day')}
          <select value={date} onChange={(e) => { setPlaying(false); seek(0); setDate(e.target.value) }} className="tabular ml-2 h-9 rounded-lg border hairline bg-surface px-2 text-sm text-text">
            {days.map((d) => (
              <option key={d.date} value={d.date}>{d.date}{d.weekday ? ` ${t(`f.ops.weekday.${d.weekday}` as MessageKey)}` : ''}{d.arrivals ? ` · ${d.arrivals}` : ''}</option>
            ))}
          </select>
        </label>
      </header>

      <div className="flex flex-wrap items-center gap-3 rounded-[14px] border hairline bg-surface/60 p-3">
        <button type="button" onClick={toggle} disabled={!data} aria-label={playing ? t('f.replay.pause') : t('f.replay.play')} className="grid size-10 place-items-center rounded-full bg-accent text-bg disabled:opacity-40">
          {playing ? <Pause aria-hidden className="size-4" /> : <Play aria-hidden className="size-4" />}
        </button>
        <button type="button" onClick={() => { setPlaying(false); seek(0) }} aria-label={t('f.replay.restart')} className="grid size-8 place-items-center rounded-full border hairline text-muted hover:text-text">
          <RotateCcw aria-hidden className="size-3.5" />
        </button>
        <span className="tabular w-14 text-lg font-medium" aria-live="off">{clockOf(now)}</span>
        <input type="range" min={0} max={Math.ceil(end)} step={1} value={Math.round(now)} onChange={(e) => seek(Number(e.target.value))} aria-label={t('f.replay.scrubber')} aria-valuetext={clockOf(now)} className="min-w-40 flex-1 accent-[var(--color-accent)]" />
        <span className="tabular text-xs text-muted">{clockOf(end)}</span>
        <Segmented label={t('f.replay.speed')} options={SPEEDS} value={speed} onChange={setSpeed} format={(s) => `${s}×`} />
        <span className="flex items-center gap-2">
          <span className="text-xs text-muted">{t('f.replay.doctors')}</span>
          <Segmented label={t('f.replay.doctors')} options={DOCTOR_COUNTS} value={doctors as (typeof DOCTOR_COUNTS)[number]} onChange={(d) => { setPlaying(false); setDoctors(d) }} format={String} />
          {whatIf && <SimulatedTag tooltip={t('f.replay.whatIf', { n: doctors })} />}
        </span>
        {motion === 'reduced' && <span className="text-xs text-muted">{t('f.replay.stepMode')}</span>}
      </div>

      {day.isError ? (
        <p className="text-sm text-l2">{t('f.replay.error')}</p>
      ) : !data ? (
        <div className="grid gap-4 lg:grid-cols-2" aria-label={t('f.replay.loading')}><div className="skeleton h-80" /><div className="skeleton h-80" /></div>
      ) : (
        <div className={cn('grid gap-4 lg:grid-cols-2', day.isFetching && 'opacity-60')}>
          <ReplayPanel ref={fcfsRef} title={t('f.replay.fcfs')} rows={data.fcfs} doctors={doctors} t={now} />
          <ReplayPanel ref={nexusRef} title={t('f.replay.nexus')} rows={data.nexus} doctors={doctors} t={now} other={data.fcfs} />
        </div>
      )}

      <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
        {t('f.replay.caption', { n: doctors })} <SimulatedTag tooltip={t('f.replay.simHint')} />
      </p>
      <p className="text-xs text-muted">{t('f.replay.legend')}</p>
    </div>
  )
}
