import { FlaskConical, Info } from 'lucide-react'
import type { LabManifest } from '@/api/lab'
import { useMetrics, useModels } from '@/api/hooks'
import { cn } from '@/lib/cn'
import { Curves } from './lab/Curves'
import { SurrogateTree } from './lab/SurrogateTree'

function Card({ title, children, className = '' }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <section aria-label={title} className={cn('min-w-0 rounded-[14px] border hairline bg-surface/60 p-5', className)}>
      <h2 className="mb-4 text-xs font-medium uppercase tracking-wider text-muted">{title}</h2>
      {children}
    </section>
  )
}
const Empty = ({ what }: { what: string }) => <p className="text-sm text-muted">{what} appears here once Part B publishes it in the model manifest.</p>
const f3 = (v?: number) => (v == null ? '—' : v.toFixed(3))

export function Component() {
  const models = useModels()
  const metrics = useMetrics()
  const m = (models.data ?? {}) as LabManifest
  const maxShap = Math.max(...(m.shap_summary ?? []).map((s) => s.mean_abs), 0.01)
  const calibration = metrics.data?.calibration ?? {}

  return (
    <div className="mx-auto max-w-[1440px] space-y-6">
      <header>
        <h1 className="flex items-center gap-3 font-display text-3xl font-semibold tracking-tight"><FlaskConical aria-hidden className="size-7 text-accent" /> Lab</h1>
        <p className="mt-2 max-w-3xl text-muted">For judges and the supervising doctor: what the models are, how they were blended, and what they learned. Blend: <span className="tabular">{m.blend_method ?? '—'}</span> · manifest <span className="tabular">{m.version ?? '—'}</span></p>
      </header>
      {m.illustrative && (
        <p role="note" className="flex items-start gap-2 rounded-xl border border-violet/40 bg-violet/10 p-3 text-sm"><Info aria-hidden className="mt-0.5 size-4 shrink-0 text-violet" />Illustrative mock data: the shapes of Part B's reports, not their numbers. Every holdout number on this site comes from the Safety page.</p>
      )}
      {models.data && m.trained === false && (
        <p role="note" className="rounded-xl border hairline bg-raised p-3 text-sm text-muted">Models are not trained yet (stub priors). Run <code className="tabular">python -m nexus train</code>.</p>
      )}

      <Card title="Model zoo (holdout)">
        {m.models?.length ? (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {m.models.map((z) => (
              <li key={z.name} className={cn('rounded-xl border p-4', z.weight ? 'border-accent/40' : 'hairline')}>
                <div className="flex items-baseline justify-between"><p className="font-medium">{z.name}</p><span className="tabular text-xs text-muted">{z.weight ? `weight ${z.weight.toFixed(2)}` : 'shown, not voting'}</span></div>
                <dl className="tabular mt-3 grid grid-cols-3 gap-2 text-sm">
                  <div><dt className="text-xs text-muted">AP</dt><dd>{f3(z.holdout?.ap)}</dd></div>
                  <div><dt className="text-xs text-muted">Recall</dt><dd>{f3(z.holdout?.recall)}</dd></div>
                  <div><dt className="text-xs text-muted">Brier</dt><dd>{f3(z.holdout?.brier)}</dd></div>
                </dl>
              </li>
            ))}
          </ul>
        ) : <Empty what="The model zoo" />}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Blend method comparison">
          {m.comparison?.length ? (
            <div className="overflow-x-auto"><table className="tabular w-full text-sm">
              <thead className="text-left text-xs text-muted"><tr>{['Method', 'AP', 'Brier', 'ECE', 'Recall', 'Primary'].map((h) => <th key={h} className="pb-2 font-medium">{h}</th>)}</tr></thead>
              <tbody>{m.comparison.map((r) => (
                <tr key={r.method} className={cn('border-t hairline', r.chosen && 'text-accent')}>
                  <td className="py-2">{r.method}{r.chosen && ' ✓'}</td><td>{f3(r.ap)}</td><td>{f3(r.brier)}</td><td>{f3(r.ece)}</td><td>{f3(r.recall)}</td><td>{f3(r.primary)}</td>
                </tr>))}</tbody>
            </table></div>
          ) : <Empty what="The blend comparison" />}
        </Card>
        <Card title="Global SHAP (mean |contribution| to P(emergency))">
          {m.shap_summary?.length ? (
            <ul className="space-y-2">{m.shap_summary.map((s) => (
              <li key={s.feature} className="grid grid-cols-[minmax(0,10rem)_1fr_3rem] items-center gap-3 text-sm">
                <span className="truncate">{s.feature}</span>
                <span className="h-2 rounded-full bg-white/5"><span className="block h-full rounded-full bg-l2" style={{ width: `${(s.mean_abs / maxShap) * 100}%` }} /></span>
                <span className="tabular text-right text-xs text-muted">{s.mean_abs.toFixed(2)}</span>
              </li>))}</ul>
          ) : <Empty what="The SHAP summary" />}
        </Card>
      </div>

      <Card title={`Surrogate tree${m.surrogate ? ` · ${(m.surrogate.fidelity * 100).toFixed(0)}% fidelity to the blend` : ''}`}>
        {m.surrogate?.nodes.length ? <SurrogateTree nodes={m.surrogate.nodes} /> : <Empty what="The surrogate tree" />}
        <p className="mt-2 text-xs text-muted">A shallow decision tree trained to mimic the ensemble: readable, and right about the ensemble's answer this often on the holdout.</p>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="EBM shape functions (glass-box challenger)">{m.ebm?.shapes.length ? <Curves curves={m.ebm.shapes} yLabel="log-odds" /> : <Empty what="EBM shapes" />}</Card>
        <Card title="Partial dependence of P(emergency)">{m.pdp?.length ? <Curves curves={m.pdp} yLabel="P(emergency)" percent /> : <Empty what="PDP curves" />}</Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Conformal sets">
          {m.conformal ? (
            <p className="text-sm">Target coverage <span className="tabular">{((1 - m.conformal.alpha) * 100).toFixed(0)}%</span>, achieved <strong className="tabular text-l4">{(m.conformal.coverage * 100).toFixed(1)}%</strong> on the holdout{m.conformal.avg_set_size != null && <>, average set size <span className="tabular">{m.conformal.avg_set_size.toFixed(2)}</span> levels</>}.</p>
          ) : <Empty what="Conformal coverage" />}
        </Card>
        <Card title="Calibration">
          {Object.keys(calibration).length ? <pre className="tabular max-h-48 overflow-auto text-xs text-muted">{JSON.stringify(calibration, null, 1)}</pre> : <p className="text-sm text-muted">Reliability curves appear here when <code className="tabular">reports/calibration.json</code> exists (served in <code className="tabular">/api/metrics</code>).</p>}
        </Card>
      </div>
    </div>
  )
}
