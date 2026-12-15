import { Gavel } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useRules } from '@/api/hooks'
import type { RuleInfo, RulesTestResponse } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { cn } from '@/lib/cn'
import { ruleVital, type RuleVital } from '@/lib/ruleVital'
import { TestPanel } from './rules/TestPanel'

const STEPS: Record<RuleInfo['step'], string> = {
  A: 'A · Level 1 now',
  B: 'B · at least Level 2',
  C: 'C · at least Level 3',
  D: 'D · never Level 5',
}
const VITALS: Array<[RuleVital | 'all', string]> = [['all', 'All vitals'], ['spo2', 'SpO2'], ['bp', 'BP'], ['pulse', 'Pulse'], ['temp', 'Temperature'], ['other', 'Text / age']]

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-pressed={active} onClick={onClick} className={cn('rounded-full border px-3 py-1.5 text-xs transition-colors', active ? 'border-accent bg-accent/10 text-accent' : 'hairline text-muted hover:text-text')}>
      {children}
    </button>
  )
}

export function Component() {
  const rules = useRules()
  const [step, setStep] = useState<RuleInfo['step'] | 'all'>('all')
  const [vital, setVital] = useState<RuleVital | 'all'>('all')
  const [tested, setTested] = useState<RulesTestResponse | null>(null)
  const fired = useMemo(() => new Set(tested?.floor.hits.map((h) => h.rule_id)), [tested])
  const rows = (rules.data ?? []).filter((r) => (step === 'all' || r.step === step) && (vital === 'all' || ruleVital(r) === vital))
  const total = rules.data?.reduce((n, r) => n + (r.hits_on_holdout ?? 0), 0)

  return (
    <div className="mx-auto max-w-[1440px]">
      <header className="mb-6">
        <h1 className="flex items-center gap-3 font-display text-3xl font-semibold tracking-tight">
          <Gavel aria-hidden className="size-7 text-accent" /> Escalation rules
        </h1>
        <p className="mt-2 max-w-3xl text-muted">
          Hard-coded from the triage primer (Sections 3 and 8). They run before any model and set a floor: no model can ever make a case less urgent than a rule says.
          {rules.data && <> {rules.data.length} rules{total != null && <>, {total.toLocaleString()} firings on the holdout week</>}.</>}
        </p>
      </header>
      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_28rem]">
        <section aria-label="Rules table">
          <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label="Filter by step">
            <Chip active={step === 'all'} onClick={() => setStep('all')}>All steps</Chip>
            {(Object.keys(STEPS) as RuleInfo['step'][]).map((s) => <Chip key={s} active={step === s} onClick={() => setStep(s)}>{STEPS[s]}</Chip>)}
          </div>
          <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by vital">
            {VITALS.map(([k, label]) => <Chip key={k} active={vital === k} onClick={() => setVital(k)}>{label}</Chip>)}
          </div>
          <div className="overflow-x-auto rounded-[14px] border hairline">
            <table className="w-full min-w-[36rem] text-sm">
              <thead className="bg-surface text-left text-xs text-muted">
                <tr>
                  <th scope="col" className="px-4 py-3 font-medium">Step</th>
                  <th scope="col" className="px-4 py-3 font-medium">Rule</th>
                  <th scope="col" className="px-4 py-3 font-medium">Forces</th>
                  <th scope="col" className="px-4 py-3 text-right font-medium">Holdout hits</th>
                </tr>
              </thead>
              <tbody>
                {rules.isPending && Array.from({ length: 8 }, (_, i) => (
                  <tr key={i} className="border-t hairline"><td colSpan={4} className="px-4 py-3"><div className="skeleton h-5" /></td></tr>
                ))}
                {rows.map((r) => (
                  <tr key={r.rule_id} data-fired={fired.has(r.rule_id) || undefined} className={cn('border-t hairline align-top transition-colors', fired.has(r.rule_id) && 'bg-accent/10')}>
                    <td className="tabular px-4 py-3 text-muted">{r.step}</td>
                    <td className="px-4 py-3">
                      <p className="font-medium">{r.description}</p>
                      <p className="tabular mt-0.5 text-xs text-muted">{r.condition}</p>
                      <p className="mt-0.5 text-xs text-muted">{r.primer_ref} · <span className="tabular">{r.rule_id}</span></p>
                    </td>
                    <td className="px-4 py-3"><LevelBadge level={r.max_level} size="sm" /></td>
                    <td className="tabular px-4 py-3 text-right">{r.hits_on_holdout ?? '—'}</td>
                  </tr>
                ))}
                {rules.data && rows.length === 0 && <tr><td colSpan={4} className="px-4 py-6 text-center text-muted">No rule matches these filters.</td></tr>}
              </tbody>
            </table>
          </div>
          {rules.isError && <p className="mt-3 text-sm text-l1">Could not load the rules.</p>}
        </section>
        <div className="xl:sticky xl:top-20 xl:self-start">
          <TestPanel onResult={setTested} />
        </div>
      </div>
    </div>
  )
}
