/**
 * F35 digital-twin scenario lab (L3): change doctors, roster, breaks, arrivals, a mass-casualty surge,
 * consult times, the opening time and a nurse triage desk for one pack day, and see the simulated waits.
 * The default scenario is exactly the brief's day (same numbers as the Queue page's FCFS vs Nexus).
 */
import { Play, RotateCcw, Save } from 'lucide-react'
import { useState } from 'react'
import { useOpsOverview } from '@/api/features/l3-ops'
import { defaultScenario, useSavedScenarios, useSaveScenario, useTwinConfig, useTwinRun, type Scenario } from '@/api/features/l3-twin'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT } from '@/i18n'
import { Optimise } from './twin/Optimise'
import { Results } from './twin/Results'
import { Saved } from './twin/Saved'
import { ScenarioForm } from './twin/ScenarioForm'

const FALLBACK_DATE = '2026-08-25'

function Card({ title, children, tag = true }: { title: string; children: React.ReactNode; tag?: boolean }) {
  return (
    <section aria-label={title} className="rounded-[14px] border hairline bg-surface/60 p-5">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-xs font-medium uppercase tracking-wider text-muted">{title}</h2>
        {tag && <SimulatedTag />}
      </div>
      {children}
    </section>
  )
}

export function Component() {
  const t = useT()
  const cfg = useTwinConfig()
  const overview = useOpsOverview()
  const date = cfg.data?.default_date ?? FALLBACK_DATE
  const [draft, setDraft] = useState<Scenario | null>(null)
  const [applied, setApplied] = useState<Scenario | null>(null)
  const [picked, setPicked] = useState<number[]>([])
  const form = draft ?? defaultScenario(date)
  const run = useTwinRun(applied ?? defaultScenario(date))
  const saved = useSavedScenarios()
  const save = useSaveScenario()
  const dirty = JSON.stringify(form) !== JSON.stringify(applied ?? defaultScenario(date))

  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="flex items-center gap-3 font-display text-3xl font-semibold tracking-tight">{t('f.twin.title')} <SimulatedTag tooltip={t('f.twin.simHint')} /></h1>
          <p className="mt-1 max-w-3xl text-sm text-muted">{t('f.twin.subtitle')}</p>
        </div>
      </header>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,30rem)_1fr]">
        <Card title={t('f.twin.scenario')} tag={false}>
          <ScenarioForm value={form} onChange={setDraft} days={overview.data?.days ?? []} />
          <div className="mt-5 flex flex-wrap gap-2">
            <button type="button" onClick={() => setApplied(form)} className="inline-flex h-9 items-center gap-2 rounded-lg bg-accent px-4 text-sm font-medium text-bg">
              <Play aria-hidden className="size-4" /> {t('f.twin.run')}
            </button>
            <button type="button" onClick={() => save.mutate(form)} disabled={save.isPending} className="inline-flex h-9 items-center gap-2 rounded-lg border hairline px-3 text-sm hover:border-accent disabled:opacity-50">
              <Save aria-hidden className="size-4" /> {t('f.twin.save')}
            </button>
            <button type="button" onClick={() => { setDraft(null); setApplied(null) }} className="inline-flex h-9 items-center gap-2 rounded-lg border hairline px-3 text-sm hover:border-accent">
              <RotateCcw aria-hidden className="size-4" /> {t('f.twin.reset')}
            </button>
          </div>
          {dirty && <p className="mt-2 text-xs text-muted">{t('f.twin.dirty')}</p>}
          {save.isSuccess && <p className="mt-2 text-xs text-muted" role="status">{t('f.twin.saved')}</p>}
        </Card>

        <Card title={t('f.twin.result')}>
          {run.isPending ? (
            <div className="space-y-3" aria-label={t('f.twin.loading')}><div className="skeleton h-20" /><div className="skeleton h-52" /></div>
          ) : run.isError || !run.data ? (
            <p className="text-sm text-l2">{t('f.twin.error')}</p>
          ) : (
            <div className={run.isFetching ? 'opacity-60 transition-opacity' : undefined}><Results r={run.data} /></div>
          )}
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card title={t('f.twin.savedTitle')}>
          <Saved items={saved.data ?? []} picked={picked} onPick={setPicked} onLoad={(s) => { setDraft(s.scenario); setApplied(s.scenario) }} />
        </Card>
        <Card title={t('f.twin.optTitle')}>
          <Optimise
            scenario={form}
            defaultLimit={cfg.data?.all_p90_max ?? 60}
            emTarget={cfg.data?.emergency_p90_max ?? 15}
            onUse={(c) => {
              const next = { ...form, doctors: c.doctors, roster: c.roster }
              setDraft(next)
              setApplied(next)
            }}
          />
        </Card>
      </div>
      <p className="text-xs text-muted">{t('f.twin.sources')}</p>
    </div>
  )
}
