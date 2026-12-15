import { ArrowRight } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import type { TriageResult } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { SplitWords } from '@/components/SplitWords'
import { easeOutExpo } from '@/design/motion'
import example from '@/mocks/fixtures/triage_chest_pain.json'

const r = example as unknown as TriageResult
const SHAP = [...(r.explanation?.shap_top ?? []), { feature: 'brought by family', value: 0.22, span: null }, { feature: 'SpO2 97 (normal)', value: -0.35, span: null }]

/** Section 5: an animated SHAP list and a counterfactual a nurse can check. */
export function Explain() {
  const reduced = useReducedMotion()
  const max = Math.max(...SHAP.map((s) => Math.abs(s.value)))
  return (
    <section aria-label="Explainability" className="mx-auto max-w-6xl px-6 py-32">
      <p className="mb-4 text-sm font-medium uppercase tracking-widest text-accent">Explainable</p>
      <SplitWords text="Every answer says why, in five seconds." className="max-w-3xl font-display text-display-md font-semibold" />
      <div className="mt-14 grid gap-6 lg:grid-cols-2">
        <div className="glass rounded-[14px] p-6">
          <p className="text-sm text-muted">What pushed OPD-4SS70U83 towards emergency</p>
          <ul className="mt-5 space-y-3">
            {SHAP.map((s, i) => {
              const up = s.value >= 0
              return (
                <li key={s.feature} className="grid grid-cols-[10rem_1fr_3rem] items-center gap-3 text-sm">
                  <span className="truncate">{s.feature}</span>
                  <span className="relative h-3 rounded-full bg-white/5">
                    <span className="absolute inset-y-0 left-1/2 w-px bg-hairline" />
                    <motion.span
                      className={up ? 'absolute inset-y-0 left-1/2 rounded-r-full bg-l2' : 'absolute inset-y-0 right-1/2 rounded-l-full bg-l5'}
                      initial={{ width: reduced ? `${(Math.abs(s.value) / max) * 50}%` : 0 }}
                      whileInView={{ width: `${(Math.abs(s.value) / max) * 50}%` }}
                      viewport={{ once: true }}
                      transition={{ duration: 0.9, delay: i * 0.1, ease: easeOutExpo }}
                    />
                  </span>
                  <span className={`tabular text-right text-xs ${up ? 'text-l2' : 'text-l5'}`}>{up ? '+' : '−'}{Math.abs(s.value).toFixed(2)}</span>
                </li>
              )
            })}
          </ul>
        </div>
        <div className="glass flex flex-col justify-center gap-6 rounded-[14px] p-6">
          <p className="text-sm text-muted">And what would change it</p>
          <motion.div initial={{ opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.8, ease: easeOutExpo }} className="flex flex-wrap items-center gap-4">
            <span className="tabular rounded-lg bg-raised px-3 py-2">If SpO2 were 95</span>
            <ArrowRight aria-hidden className="size-5 text-muted" />
            <LevelBadge level={3} />
          </motion.div>
          <motion.div initial={{ opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.8, delay: 0.15, ease: easeOutExpo }} className="flex flex-wrap items-center gap-4">
            <span className="tabular rounded-lg bg-raised px-3 py-2">Remove “thanda pasina”</span>
            <ArrowRight aria-hidden className="size-5 text-muted" />
            <LevelBadge level={4} />
          </motion.div>
          <p className="text-sm text-muted">Counterfactuals re-run the real pipeline with one change, so the nurse sees which finding drives the level and can check it at the bedside.</p>
        </div>
      </div>
    </section>
  )
}
