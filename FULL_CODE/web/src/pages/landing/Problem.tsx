import { motion } from 'motion/react'
import { SplitWords } from '@/components/SplitWords'
import { StatCounter } from '@/components/StatCounter'
import { easeOutExpo } from '@/design/motion'

const STATS = [
  { value: 25, format: (v: number) => `${Math.round(v)} min`, label: 'median wait for a true emergency under first-come-first-served, in the training data', color: 'var(--color-l2)' },
  { value: 25, format: (v: number) => `1 in ${Math.round(v)}`, label: 'OPD visits is a true emergency (Level 1 or 2), hidden among coughs and eye flu', color: 'var(--color-l1)' },
  { value: 20, format: (v: number) => `${Math.round(v)}×`, label: 'what a missed emergency costs in the scorer, compared with sending someone in early', color: 'var(--color-accent)' },
]

/** Section 2: the problem in numbers (count-up). */
export function Problem() {
  return (
    <section aria-labelledby="problem" className="mx-auto max-w-6xl px-6 py-32">
      <p className="mb-4 text-sm font-medium uppercase tracking-widest text-accent">The problem</p>
      <SplitWords text="A queue in arrival order hides the patient who can't wait." className="max-w-3xl font-display text-display-md font-semibold" />
      <h2 id="problem" className="sr-only">The problem in numbers</h2>
      <ul className="mt-16 grid gap-6 md:grid-cols-3">
        {STATS.map((s, i) => (
          <motion.li
            key={s.label}
            initial={{ opacity: 0, y: 30 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: '-10% 0px' }}
            transition={{ duration: 0.9, delay: i * 0.12, ease: easeOutExpo }}
            className="glass rounded-[14px] p-6"
          >
            <StatCounter value={s.value} format={s.format} className="tabular block font-display text-6xl font-semibold" />
            <span aria-hidden className="mt-4 block h-px w-16" style={{ background: s.color }} />
            <p className="mt-4 text-muted">{s.label}</p>
          </motion.li>
        ))}
      </ul>
    </section>
  )
}
