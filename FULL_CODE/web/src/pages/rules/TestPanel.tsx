import { FlaskConical, Play } from 'lucide-react'
import { useState } from 'react'
import { useRulesTest } from '@/api/hooks'
import type { Pregnant, RulesTestRequest, RulesTestResponse, VitalName } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { RuleBanner } from '@/components/RuleBanner'
import { Button } from '@/components/ui/button'
import { VitalChip } from '@/components/VitalChip'
import { cn } from '@/lib/cn'
import { g, VITAL_LABELS } from '@/lib/vitals'

type Values = Record<'age_years' | 'age_months' | VitalName, string> & { pregnant: Pregnant | '' }

const EMPTY: Values = { age_years: '40', age_months: '', pregnant: '', bp_systolic: '', bp_diastolic: '', pulse_bpm: '', temp_c: '', spo2_pct: '' }

/** The five presets from the Part D spec ("Rules"). */
const PRESETS: Array<{ label: string; values: Partial<Values> }> = [
  { label: 'SpO2 88', values: { spo2_pct: '88' } },
  { label: 'BP 0/0', values: { bp_systolic: '0', bp_diastolic: '0' } },
  { label: 'Temp 101.3 (°F)', values: { temp_c: '101.3' } },
  { label: 'Infant 2 months, 38.4 °C', values: { age_years: '0', age_months: '2', temp_c: '38.4' } },
  { label: 'Pulse 722', values: { pulse_bpm: '722' } },
]

const num = (v: string) => (v.trim() === '' || !Number.isFinite(Number(v)) ? null : Number(v))

function toRequest(v: Values): RulesTestRequest {
  return {
    age_years: Number(v.age_years || 0),
    age_months: num(v.age_months),
    pregnant: v.pregnant || null,
    bp_systolic: num(v.bp_systolic),
    bp_diastolic: num(v.bp_diastolic),
    pulse_bpm: num(v.pulse_bpm),
    temp_c: num(v.temp_c),
    spo2_pct: num(v.spo2_pct),
  }
}

const input = 'tabular h-10 w-full rounded-lg border hairline bg-surface px-3 text-sm focus:border-accent focus:outline-none'

export function TestPanel({ onResult }: { onResult: (r: RulesTestResponse | null) => void }) {
  const [values, setValues] = useState<Values>(EMPTY)
  const test = useRulesTest()
  const run = (v: Values) =>
    test.mutate(toRequest(v), { onSuccess: onResult, onError: () => onResult(null) })
  const set = (k: keyof Values, v: string) => setValues((s) => ({ ...s, [k]: v }))
  const data = test.data
  const vitalNames = Object.keys(VITAL_LABELS) as VitalName[]
  // Only the vitals that were typed (BP 0/0 counts: the point of that preset is "0 means not measured").
  const sent = test.variables
  const shown = data && sent ? vitalNames.filter((n) => sent[n] != null) : []

  return (
    <section aria-labelledby="test-it" className="rounded-[14px] border hairline bg-surface/60 p-5">
      <h2 id="test-it" className="flex items-center gap-2 font-display text-xl font-semibold">
        <FlaskConical aria-hidden className="size-5 text-accent" /> Test it
      </h2>
      <p className="mt-1 text-sm text-muted">Type vitals and an age: the server cleans them and applies the rule floor live.</p>
      <div className="mt-4 flex flex-wrap gap-2" aria-label="Presets">
        {PRESETS.map((p) => (
          <button
            key={p.label}
            type="button"
            onClick={() => {
              const v = { ...EMPTY, ...p.values }
              setValues(v)
              run(v)
            }}
            className="rounded-full border hairline px-3 py-1.5 text-xs hover:border-accent hover:text-accent"
          >
            {p.label}
          </button>
        ))}
      </div>
      <form
        className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault()
          run(values)
        }}
      >
        <label className="text-xs text-muted">Age (years)<input className={cn(input, 'mt-1')} inputMode="numeric" value={values.age_years} onChange={(e) => set('age_years', e.target.value)} /></label>
        <label className="text-xs text-muted">Months (&lt; 2 y)<input className={cn(input, 'mt-1')} inputMode="numeric" value={values.age_months} onChange={(e) => set('age_months', e.target.value)} /></label>
        <label className="col-span-2 text-xs text-muted">
          Pregnant
          <select className={cn(input, 'mt-1')} value={values.pregnant} onChange={(e) => set('pregnant', e.target.value)}>
            <option value="">not asked</option><option value="Y">Yes</option><option value="N">No</option><option value="unknown">Unknown</option>
          </select>
        </label>
        {vitalNames.map((n) => (
          <label key={n} className="text-xs text-muted">
            {VITAL_LABELS[n].short} ({VITAL_LABELS[n].unit})
            <input className={cn(input, 'mt-1')} inputMode="decimal" value={values[n]} onChange={(e) => set(n, e.target.value)} />
          </label>
        ))}
        <Button type="submit" variant="primary" className="col-span-2 mt-auto sm:col-span-1" disabled={test.isPending}>
          <Play aria-hidden className="size-4" /> Run
        </Button>
      </form>

      <div className="mt-5 min-h-40 space-y-4" aria-live="polite" aria-busy={test.isPending}>
        {test.isError && <p className="text-sm text-l1">The server rejected the request (age 0–120, months 0–23).</p>}
        {data && (
          <>
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-sm text-muted">Floor: no model may suggest less urgent than</span>
              <LevelBadge level={data.floor.max_allowed_level} size="sm" />
              {!data.floor.hits.length && <span className="text-sm text-muted">(no rule fired)</span>}
            </div>
            <RuleBanner floor={data.floor} />
            {shown.length > 0 && (
              <ul className="space-y-1.5">
                {shown.map((n) => {
                  const r = data.vitals.readings[n]
                  return (
                    <li key={n} className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="w-28 text-muted">{VITAL_LABELS[n].label}</span>
                      <span className="tabular">{r.raw == null ? '—' : g(r.raw)} → {r.value == null ? '—' : `${g(r.value)} ${VITAL_LABELS[n].unit}`}</span>
                      <VitalChip reading={r} />
                    </li>
                  )
                })}
              </ul>
            )}
            {data.vitals.escalate_on_doubt.map((d) => <p key={d} className="text-sm text-abstain">{d}</p>)}
          </>
        )}
      </div>
    </section>
  )
}
