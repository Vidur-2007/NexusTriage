import { Gavel, HeartPulse } from 'lucide-react'
import { motion } from 'motion/react'
import { useMetrics, useRules } from '@/api/hooks'
import { LevelBadge } from '@/components/LevelBadge'
import { SplitWords } from '@/components/SplitWords'
import { StatCounter } from '@/components/StatCounter'
import { easeOutExpo } from '@/design/motion'

/** Section 4: the six Level 1/2 escalation rules that fire most on the holdout and the live emergency recall from /api/metrics. */
export function SafetyFirst() {
  const rules = useRules()
  const metrics = useMetrics()
  const top = [...(rules.data ?? [])]
    .filter((r) => r.step === 'A' || r.step === 'B')
    .sort((a, b) => (b.hits_on_holdout ?? 0) - (a.hits_on_holdout ?? 0) || a.max_level - b.max_level)
    .slice(0, 6)
  const score = metrics.data?.score
  return (
    <section aria-label="Safety first" className="mx-auto max-w-6xl px-6 py-32">
      <p className="mb-4 text-sm font-medium uppercase tracking-widest text-accent">Safety first</p>
      <SplitWords text="Rules a nurse can read sit above every model." className="max-w-3xl font-display text-display-md font-semibold" />
      <div className="mt-14 grid gap-6 lg:grid-cols-[1fr_22rem]">
        <ul className="grid gap-4 sm:grid-cols-2">
          {top.map((r, i) => (
            <motion.li
              key={r.rule_id}
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: '-10% 0px' }}
              transition={{ duration: 0.7, delay: i * 0.07, ease: easeOutExpo }}
              className="glass rounded-[14px] p-5"
            >
              <div className="flex items-start justify-between gap-3">
                <Gavel aria-hidden className="size-4 text-muted" />
                <LevelBadge level={r.max_level} size="sm" />
              </div>
              <p className="mt-3 font-medium">{r.description}</p>
              <p className="tabular mt-1 text-xs text-muted">{r.primer_ref} · fired {r.hits_on_holdout ?? '—'}× on the holdout week</p>
            </motion.li>
          ))}
          {rules.isPending && Array.from({ length: 6 }, (_, i) => <li key={i} className="skeleton h-28" />)}
        </ul>
        <div className="glass flex flex-col justify-between rounded-[14px] p-6">
          <p className="flex items-center gap-2 text-sm font-medium text-l1"><HeartPulse aria-hidden className="size-4" /> Emergency recall, holdout week</p>
          {score ? (
            <div>
              <StatCounter value={score.emergency_recall * 100} format={(v) => `${v.toFixed(1)}%`} className="tabular block font-display text-7xl font-semibold" />
              <p className="mt-2 text-muted">{score.n_true_emergencies - score.n_missed_emergencies} of {score.n_true_emergencies} true emergencies caught, scored by the organisers’ own evaluator. Live from <code className="tabular text-xs">/api/metrics</code>.</p>
            </div>
          ) : <div className="skeleton h-24" />}
          <a href="/safety" className="mt-6 text-sm text-accent underline-offset-4 hover:underline">See every number on the safety page →</a>
        </div>
      </div>
    </section>
  )
}
