import { RotateCcw, SlidersHorizontal } from 'lucide-react'
import { LayoutGroup } from 'motion/react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useWhatIf } from '@/api/hooks'
import type { TriageRequest, TriageResult, VitalName } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { Slider } from '@/components/ui/slider'
import { useLabels } from '@/i18n/labels'
import { g, VITAL_LABELS } from '@/lib/vitals'

const RANGES: Record<VitalName, [number, number, number]> = {
  bp_systolic: [40, 240, 1],
  bp_diastolic: [20, 140, 1],
  pulse_bpm: [30, 200, 1],
  temp_c: [34, 42, 0.1],
  spo2_pct: [70, 100, 1],
}
const DEFAULTS: Record<VitalName, number> = { bp_systolic: 120, bp_diastolic: 80, pulse_bpm: 80, temp_c: 37, spo2_pct: 98 }
const NAMES = Object.keys(RANGES) as VitalName[]
const DEBOUNCE_MS = 150

/** Sliders on each vital and checkboxes to drop matched phrases → POST /api/whatif (never queued or audited). */
export function WhatIf({ record, result }: { record: TriageRequest; result: TriageResult }) {
  const { t, vital, levelShort } = useLabels()
  const start = useMemo(() => {
    const v = {} as Record<VitalName, number | null>
    for (const n of NAMES) v[n] = result.vitals.readings[n].value
    return v
  }, [result])
  const [vitals, setVitals] = useState(start)
  const [dropped, setDropped] = useState<string[]>([])
  const whatif = useWhatIf()
  const phrases = [...new Set(result.text.flags.map((f) => f.phrase).filter(Boolean))]
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)

  const changes = useMemo(() => {
    const c: Record<string, unknown> = {}
    for (const n of NAMES) if (vitals[n] !== start[n]) c[n] = vitals[n]
    if (dropped.length) {
      let text = record.chief_complaint ?? ''
      for (const p of dropped) text = text.replace(p, ' ').replace(/\s{2,}/g, ' ')
      c.chief_complaint = text.trim()
    }
    return c
  }, [vitals, dropped, start, record])
  const dirty = Object.keys(changes).length > 0
  const { mutate } = whatif

  useEffect(() => {
    if (!dirty) return
    clearTimeout(timer.current)
    timer.current = setTimeout(() => mutate({ record, changes }), DEBOUNCE_MS)
    return () => clearTimeout(timer.current)
  }, [changes, dirty, record, mutate])

  const shown = dirty && whatif.data ? whatif.data : result
  const reset = () => {
    setVitals(start)
    setDropped([])
    whatif.reset()
  }

  return (
    <section aria-label={t('whatif.title')} className="rounded-[14px] border hairline p-4">
      <div className="mb-3 flex items-center gap-2">
        <SlidersHorizontal aria-hidden className="size-4 text-accent" />
        <h3 className="text-sm font-medium">{t('whatif.title')}</h3>
        <span className="text-xs text-muted">{t('whatif.hint')}</span>
        {dirty && <button type="button" onClick={reset} className="ml-auto flex items-center gap-1 text-xs text-muted hover:text-text"><RotateCcw aria-hidden className="size-3" /> {t('whatif.reset')}</button>}
      </div>
      <LayoutGroup id="whatif">
        <div className="mb-4 flex min-h-16 items-center gap-3" aria-live="polite">
          <LevelBadge level={shown.level} layoutId="whatif-badge" />
          {dirty && shown.level !== result.level && <span className="text-xs text-muted">{t('whatif.was', { level: levelShort(result.level) })}</span>}
        </div>
      </LayoutGroup>
      {dirty && whatif.data && whatif.data.rule_floor.hits.length > 0 && (
        <ul className="mb-3 space-y-0.5 text-xs text-muted">{whatif.data.rule_floor.hits.map((h) => <li key={h.rule_id}>{h.reason}</li>)}</ul>
      )}
      <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
        {NAMES.map((n) => {
          const [min, max, step] = RANGES[n]
          const v = vitals[n]
          return (
            <div key={n}>
              <div className="flex items-baseline justify-between text-xs">
                <span className="text-muted">{vital(n)}</span>
                <span className="tabular">{v == null ? t('form.notMeasured') : `${g(v)} ${VITAL_LABELS[n].unit}`}</span>
              </div>
              <Slider
                label={`${vital(n)} what-if`}
                min={min}
                max={max}
                step={step}
                value={[v ?? DEFAULTS[n]]}
                onValueChange={([x]) => setVitals((s) => ({ ...s, [n]: x == null ? null : Math.round(x / step) * step }))}
                className={v == null ? 'opacity-40' : ''}
              />
            </div>
          )
        })}
      </div>
      {phrases.length > 0 && (
        <fieldset className="mt-4">
          <legend className="mb-1 text-xs text-muted">{t('whatif.remove')}</legend>
          {phrases.map((p) => (
            <label key={p} className="mr-4 inline-flex items-center gap-2 text-sm">
              <input type="checkbox" checked={dropped.includes(p)} onChange={(e) => setDropped((d) => (e.target.checked ? [...d, p] : d.filter((x) => x !== p)))} className="size-4 accent-[var(--color-accent)]" />
              “{p}”
            </label>
          ))}
        </fieldset>
      )}
    </section>
  )
}
