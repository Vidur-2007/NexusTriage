import { motion, useReducedMotion, useScroll, useTransform } from 'motion/react'
import { useRef, type ReactNode } from 'react'
import type { TriageResult, VitalName } from '@/api/types'
import { CostChart } from '@/components/CostChart'
import { HighlightedComplaint } from '@/components/HighlightedComplaint'
import { LevelBadge } from '@/components/LevelBadge'
import { ModelVotes } from '@/components/ModelVotes'
import { RuleBanner } from '@/components/RuleBanner'
import { SplitWords } from '@/components/SplitWords'
import { VitalChip } from '@/components/VitalChip'
import { easeOutExpo } from '@/design/motion'
import { g, VITAL_LABELS } from '@/lib/vitals'
import example from '@/mocks/fixtures/triage_chest_pain.json'

// The master-spec example (OPD-4SS70U83): a 66-year-old diabetic, "pet mein gas, thanda pasina".
const r = example as unknown as TriageResult

const STEPS: Array<{ n: string; title: string; body: string; visual: ReactNode }> = [
  {
    n: '01',
    title: 'Clean the vitals',
    body: 'Typos are recovered, never guessed: 102.7 in the °C box is read as °F; SpO2 999 is flagged for a re-measure.',
    visual: (
      <ul className="space-y-2">
        {(Object.keys(r.vitals.readings) as VitalName[]).map((n) => (
          <li key={n} className="flex items-center justify-between gap-3 text-sm">
            <span className="text-muted">{VITAL_LABELS[n].label}</span>
            <span className="tabular">{g(r.vitals.readings[n].value ?? 0)} {VITAL_LABELS[n].unit}</span>
            <VitalChip reading={r.vitals.readings[n]} />
          </li>
        ))}
        <li className="pt-1"><VitalChip reading={{ state: 'recovered', note: '102.7 read as °F → 39.3 °C' }} /></li>
      </ul>
    ),
  },
  {
    n: '02',
    title: 'Read the complaint',
    body: 'Hinglish, Devanagari, Telugu in Latin script: a lexicon finds the red flags, the model weighs every word.',
    visual: <HighlightedComplaint text={r.text.original} flags={r.text.flags} shap={r.explanation?.shap_top ?? []} />,
  },
  {
    n: '03',
    title: 'Hard rules first',
    body: 'The primer’s escalation rules run before any model and set a floor that nothing below can lower.',
    visual: <RuleBanner floor={r.rule_floor} />,
  },
  {
    n: '04',
    title: 'An ensemble, calibrated',
    body: 'Gradient-boosted models vote on P(emergency) for what the rules can’t see; the blend is calibrated, not guessed.',
    visual: <ModelVotes model={r.model} />,
  },
  {
    n: '05',
    title: 'Pick the cheapest safe answer',
    body: 'Expected cost from the scorer’s own constants decides the level, or says “send to nurse now” when that is cheapest.',
    visual: <CostChart decision={r.decision} />,
  },
  {
    n: '06',
    title: 'The nurse decides',
    body: 'A level, a department and five-second reasons. Accept, escalate, re-measure or override: every action is audited.',
    visual: (
      <div className="space-y-3">
        <LevelBadge level={r.level} />
        <p className="text-sm text-muted">{r.department} · {r.red_flags.join(', ')}</p>
      </div>
    ),
  },
]

function StepCard({ step, index }: { step: (typeof STEPS)[number]; index: number }) {
  return (
    <motion.article
      initial={{ opacity: 0.25, scale: 0.96 }}
      whileInView={{ opacity: 1, scale: 1 }}
      viewport={{ amount: 0.6 }}
      transition={{ duration: 0.6, ease: easeOutExpo }}
      className="glass flex w-[min(86vw,30rem)] shrink-0 flex-col rounded-[14px] p-6 md:p-8"
      aria-label={`Step ${index + 1}: ${step.title}`}
    >
      <p className="tabular text-sm text-accent">{step.n}</p>
      <h3 className="mt-2 font-display text-2xl font-semibold">{step.title}</h3>
      <p className="mt-2 text-muted">{step.body}</p>
      <div className="mt-6 flex-1 rounded-xl border hairline bg-bg/60 p-4">{step.visual}</div>
    </motion.article>
  )
}

/** Section 3: the pipeline as a pinned horizontal scroll over one real example. Vertical on phones / reduced motion. */
export function Pipeline() {
  const reduced = useReducedMotion()
  const target = useRef<HTMLElement>(null)
  const track = useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({ target, offset: ['start start', 'end end'] })
  const x = useTransform(scrollYProgress, (p) => {
    const el = track.current
    if (!el) return 0
    return -p * Math.max(el.scrollWidth - window.innerWidth + 48, 0)
  })
  const intro = (
    <div className="px-6 md:px-12">
      <p className="mb-4 text-sm font-medium uppercase tracking-widest text-accent">How it works</p>
      <SplitWords text="One real form, six steps, under a second." className="max-w-3xl font-display text-display-md font-semibold" />
      <p className="mt-3 max-w-xl text-muted">Visit OPD-4SS70U83: “mujhe subah se pet mein gas hai, thanda pasina aa raha hai”, a 66-year-old on sugar tablets. A keyword list sees indigestion.</p>
    </div>
  )

  if (reduced) {
    return (
      <section id="how" aria-label="How it works" className="py-24">
        {intro}
        <div className="mt-10 flex flex-col items-center gap-6 px-6">{STEPS.map((s, i) => <StepCard key={s.n} step={s} index={i} />)}</div>
      </section>
    )
  }
  return (
    <section id="how" ref={target} aria-label="How it works" className="relative h-[420vh] max-md:h-auto">
      <div className="sticky top-0 flex h-dvh flex-col justify-center overflow-hidden max-md:static max-md:h-auto max-md:py-24">
        {intro}
        <motion.div ref={track} style={{ x }} className="mt-10 flex gap-6 px-6 max-md:!transform-none max-md:flex-col max-md:items-center md:px-12">
          {STEPS.map((s, i) => <StepCard key={s.n} step={s} index={i} />)}
        </motion.div>
      </div>
    </section>
  )
}
