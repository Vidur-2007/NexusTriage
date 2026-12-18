/** Grid search for the fewest doctor-hours meeting both wait targets (simulated). */
import { Wand2 } from 'lucide-react'
import { useState } from 'react'
import { useOptimise, type Candidate, type Scenario } from '@/api/features/l3-twin'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { fmtMin, useRosterLabel } from './format'

export function Optimise({ scenario, defaultLimit, emTarget, onUse }: { scenario: Scenario; defaultLimit: number; emTarget: number; onUse: (c: Candidate) => void }) {
  const t = useT()
  const opt = useOptimise()
  const label = useRosterLabel()
  const [limit, setLimit] = useState(defaultLimit)
  const d = opt.data
  const sorted = d ? [...d.candidates].sort((a, b) => Number(b.meets) - Number(a.meets) || a.doctor_hours - b.doctor_hours) : []
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">{t('f.twin.optHint', { em: emTarget })}</p>
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 text-sm">
          {t('f.twin.allLimit')}
          <input type="number" min={5} max={600} step={5} value={limit} onChange={(e) => setLimit(Number(e.target.value))} className="tabular h-8 w-20 rounded-md border hairline bg-surface px-2" />
          {t('f.twin.min')}
        </label>
        <button type="button" onClick={() => opt.mutate({ scenario, all_p90_max: limit })} disabled={opt.isPending} className="inline-flex h-8 items-center gap-2 rounded-lg bg-accent px-3 text-sm font-medium text-bg disabled:opacity-50">
          <Wand2 aria-hidden className="size-4" /> {t('f.twin.optimise')}
        </button>
      </div>
      {opt.isError && <p role="alert" className="text-sm text-l2">{t('f.twin.error')}</p>}
      {d && (
        <>
          <p className="text-sm" data-best>
            {d.best
              ? t('f.twin.best', { label: label(d.best), hours: d.best.doctor_hours.toFixed(1), em: fmtMin(d.best.emergency_p90), all: fmtMin(d.best.all_p90) })
              : t('f.twin.noBest')}
            {' '}
            {t('f.twin.briefLine', { hours: d.brief.doctor_hours.toFixed(1), em: fmtMin(d.brief.emergency_p90), all: fmtMin(d.brief.all_p90) })}
          </p>
          {d.best && (
            <button type="button" onClick={() => onUse(d.best!)} className="rounded-lg border hairline px-3 py-1 text-xs hover:border-accent">{t('f.twin.useBest')}</button>
          )}
          <div className="max-h-64 overflow-auto rounded-lg border hairline">
            <table className="tabular w-full text-sm">
              <thead className="sticky top-0 bg-surface text-left text-xs text-muted">
                <tr><th className="px-3 py-1.5 font-medium">{t('f.twin.roster')}</th><th className="px-3 py-1.5 font-medium">{t('f.twin.k.doctorHours')}</th><th className="px-3 py-1.5 font-medium">{t('f.twin.k.emP90')}</th><th className="px-3 py-1.5 font-medium">{t('f.twin.k.allP90')}</th></tr>
              </thead>
              <tbody>
                {sorted.map((c) => (
                  <tr key={c.label} className={cn('border-t hairline', c.meets ? '' : 'text-muted')} data-meets={c.meets}>
                    <td className="px-3 py-1">{label(c)}{c === d.best && ' ✓'}</td>
                    <td className="px-3 py-1">{c.doctor_hours.toFixed(1)}</td>
                    <td className="px-3 py-1">{fmtMin(c.emergency_p90)}</td>
                    <td className="px-3 py-1">{fmtMin(c.all_p90)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
