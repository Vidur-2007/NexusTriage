import { HeartPulse, Users } from 'lucide-react'
import { useMetrics } from '@/api/hooks'
import type { Score } from '@/api/types'
import { StatCounter } from '@/components/StatCounter'
import { Confusion } from './safety/Confusion'
import { Ladder } from './safety/Ladder'

const pct = (v: number) => `${(v * 100).toFixed(1)}%`

function Card({ title, children, className = '' }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <section aria-label={title} className={`rounded-[14px] border hairline bg-surface/60 p-5 ${className}`}>
      <h2 className="mb-4 text-xs font-medium uppercase tracking-wider text-muted">{title}</h2>
      {children}
    </section>
  )
}

const PARTS: Array<{ key: string; label: string; value: (s: Score) => number }> = [
  { key: 'safety', label: 'Normalised safety', value: (s) => s.normalised_safety_score },
  { key: 'emergency_recall', label: 'Emergency recall', value: (s) => s.emergency_recall },
  { key: 'department_accuracy', label: 'Department accuracy', value: (s) => s.department_accuracy },
  { key: 'red_flag_f1', label: 'Red-flag F1', value: (s) => s.red_flag_micro_f1 },
]

const COSTS: Array<{ key: keyof Score['cost_breakdown']; label: string; color: string }> = [
  { key: 'missed_emergencies', label: 'Missed emergencies', color: 'var(--color-l1)' },
  { key: 'under_triage_non_emergency', label: 'Under-triage (non-emergency)', color: 'var(--color-l2)' },
  { key: 'over_triage', label: 'Over-triage', color: 'var(--color-l3)' },
  { key: 'abstain', label: 'Sent to nurse (abstain)', color: 'var(--color-abstain)' },
]

function Parts({ score }: { score: Score }) {
  return (
    <ul className="space-y-3">
      {PARTS.map((p) => {
        const v = p.value(score)
        const w = score.weights[p.key] ?? 0
        return (
          <li key={p.key}>
            <div className="flex items-baseline justify-between text-sm">
              <span>{p.label} <span className="tabular text-xs text-muted">× {w}</span></span>
              <span className="tabular">{v.toFixed(3)} <span className="text-muted">→ +{(v * w).toFixed(3)}</span></span>
            </div>
            <div className="mt-1 h-2 rounded-full bg-white/5"><div className="h-full rounded-full bg-accent" style={{ width: `${Math.max(v, 0) * 100}%` }} /></div>
          </li>
        )
      })}
    </ul>
  )
}

function CostBreakdown({ score }: { score: Score }) {
  const total = COSTS.reduce((a, c) => a + score.cost_breakdown[c.key], 0)
  return (
    <div>
      <div className="flex h-6 overflow-hidden rounded-full" role="img" aria-label={COSTS.map((c) => `${c.label} ${score.cost_breakdown[c.key]}`).join(', ')}>
        {COSTS.map((c) => <div key={c.key} style={{ width: `${(score.cost_breakdown[c.key] / total) * 100}%`, backgroundColor: c.color }} />)}
      </div>
      <ul className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
        {COSTS.map((c) => (
          <li key={c.key} className="flex items-center gap-2">
            <span className="size-2.5 shrink-0 rounded-full" style={{ backgroundColor: c.color }} />
            <span className="flex-1">{c.label}</span>
            <span className="tabular">{score.cost_breakdown[c.key].toLocaleString()}</span>
            <span className="tabular w-12 text-right text-muted">{((score.cost_breakdown[c.key] / total) * 100).toFixed(0)}%</span>
          </li>
        ))}
      </ul>
      <p className="tabular mt-3 text-xs text-muted">
        Team cost {score.team_cost.toLocaleString()} vs {score.reference_cost_all_level4.toLocaleString()} if every patient were Level 4 · {score.mean_cost_per_case.toFixed(3)} per case
      </p>
    </div>
  )
}

export function Component() {
  const { data, isPending, isError } = useMetrics()
  if (isPending) return <div className="mx-auto max-w-[1440px] space-y-4"><div className="skeleton h-48" /><div className="skeleton h-64" /></div>
  if (isError || !data) return <p className="text-l1">Could not load metrics.</p>
  const s = data.score
  if (!s) return <p className="text-muted">No holdout run yet: run <code className="tabular">python -m nexus run --split holdout</code>.</p>
  const caught = s.n_true_emergencies - s.n_missed_emergencies
  const nurseLoad = (data.abstain_rate ?? s.n_abstain / s.n_scored) * 100
  const lat = data.latency as { p50_ms?: number; p95_ms?: number; models?: string }

  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header>
        <h1 className="font-display text-3xl font-semibold tracking-tight">Safety</h1>
        <p className="tabular mt-1 text-sm text-muted">Holdout week 23–29 Aug · {s.n_scored.toLocaleString()} visits · official evaluator · run {data.run_id}</p>
      </header>

      <section aria-label="Emergency recall" className="relative overflow-hidden rounded-[14px] border border-l1/30 bg-gradient-to-br from-l1/12 via-surface to-surface p-6 md:p-8">
        <p className="flex items-center gap-2 text-sm font-medium text-l1"><HeartPulse aria-hidden className="size-4" /> Emergency recall</p>
        <div className="mt-2 flex flex-wrap items-end gap-x-8 gap-y-3">
          <StatCounter value={s.emergency_recall * 100} format={(v) => `${v.toFixed(1)}%`} className="tabular font-display text-display-lg font-semibold md:text-display-xl" />
          <p className="pb-3 text-lg">
            <strong className="tabular">{caught}</strong> of <strong className="tabular">{s.n_true_emergencies}</strong> emergencies caught
            <span className="block text-sm text-muted">{s.n_missed_emergencies} missed · each one costs 20× an over-triage in the scorer</span>
          </p>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Primary score">
          <p className="tabular font-display text-5xl font-semibold">{s.primary_score.toFixed(4)}</p>
          <p className="mt-1 text-xs text-muted">range −0.6 to 1.0 · weighted sum of four parts</p>
          <div className="mt-5"><Parts score={s} /></div>
        </Card>
        <Card title="Where the cost comes from" className="lg:col-span-2">
          <CostBreakdown score={s} />
          <div className="mt-6 grid gap-4 border-t hairline pt-5 sm:grid-cols-3">
            <div>
              <p className="flex items-center gap-1.5 text-xs text-muted"><Users aria-hidden className="size-3.5" /> Nurse load</p>
              <p className="tabular mt-1 text-2xl font-semibold text-abstain">{nurseLoad.toFixed(1)} <span className="text-sm font-normal text-muted">per 100 patients</span></p>
              <p className="text-xs text-muted">sent straight to the nurse (ABSTAIN); {s.n_abstain_on_unassessable} of {s.n_unassessable_in_truth} truly unassessable caught</p>
            </div>
            <div>
              <p className="text-xs text-muted">Exact level (non-abstained)</p>
              <p className="tabular mt-1 text-2xl font-semibold">{pct(s.exact_level_accuracy_non_abstained)}</p>
              <p className="text-xs text-muted">{s.n_over_triage.toLocaleString()} over-triaged · {s.n_under_triage_non_emergency} under-triaged</p>
            </div>
            <div>
              <p className="text-xs text-muted">Latency (HTTP, with explanation)</p>
              <p className="tabular mt-1 text-2xl font-semibold">{lat.p50_ms ?? '—'} <span className="text-sm font-normal text-muted">ms p50</span></p>
              <p className="tabular text-xs text-muted">p95 {lat.p95_ms ?? '—'} ms · models {lat.models ?? '—'}</p>
            </div>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card title="Confusion: true × predicted" className="lg:col-span-3"><Confusion matrix={s.confusion_true_by_pred} /></Card>
        <Card title={`Missed emergencies (${s.n_missed_emergencies})`} className="lg:col-span-2">
          <p className="mb-3 text-sm text-muted">True Level 1–2 visits we sent to Level 3–5. The first {s.missed_emergency_examples.length} from the evaluator:</p>
          <ul className="tabular grid grid-cols-2 gap-1.5 text-sm">
            {s.missed_emergency_examples.map((id) => <li key={id} className="rounded-md bg-raised px-2 py-1">{id}</li>)}
          </ul>
          <p className="mt-3 text-xs text-muted">Complaint text and "why missed" need a per-case report from the backend (asked of Part A).</p>
        </Card>
      </div>

      <Card title="Score ladder (holdout)"><Ladder rows={data.ladder} /></Card>
    </div>
  )
}
