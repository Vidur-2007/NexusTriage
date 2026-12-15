import { Database, Hand, ShieldCheck, TriangleAlert } from 'lucide-react'
import { motion } from 'motion/react'
import { SplitWords } from '@/components/SplitWords'
import { easeOutExpo } from '@/design/motion'

const ITEMS = [
  { icon: ShieldCheck, title: 'Clinician-assisting', body: 'It suggests; the triage nurse decides. A nurse can always escalate; only a doctor, with a reason, can de-escalate.' },
  { icon: Hand, title: 'Human in the loop', body: '“Send to nurse now” is an answer, not a failure: when the form can’t support a decision, a person looks immediately.' },
  { icon: Database, title: 'Synthetic data only', body: 'Built and scored on the hackathon’s synthetic OPD records. No real patient data, and not validated for clinical use.' },
  { icon: TriangleAlert, title: 'Known limits', body: 'Atypical wording, blank complaints and impossible vitals are where it struggles; the model card lists them plainly.' },
]

/** Section 7: responsibility. */
export function Responsibility() {
  return (
    <section aria-label="Responsibility" className="mx-auto max-w-6xl px-6 py-32">
      <p className="mb-4 text-sm font-medium uppercase tracking-widest text-accent">Responsibility</p>
      <SplitWords text="Built to support a nurse, never to replace one." className="max-w-3xl font-display text-display-md font-semibold" />
      <ul className="mt-14 grid gap-4 sm:grid-cols-2">
        {ITEMS.map((it, i) => (
          <motion.li key={it.title} initial={{ opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: '-10% 0px' }} transition={{ duration: 0.7, delay: i * 0.08, ease: easeOutExpo }} className="glass rounded-[14px] p-6">
            <it.icon aria-hidden className="size-5 text-accent" />
            <p className="mt-3 font-display text-lg font-semibold">{it.title}</p>
            <p className="mt-1 text-muted">{it.body}</p>
          </motion.li>
        ))}
      </ul>
      <p className="mt-6 text-sm"><a href="/model-card" className="text-accent underline-offset-4 hover:underline">Read the model card →</a></p>
    </section>
  )
}
