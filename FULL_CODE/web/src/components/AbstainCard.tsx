import { Hand } from 'lucide-react'
import { motion } from 'motion/react'
import type { TriageResult, VitalName } from '@/api/types'
import { springs } from '@/design/motion'
import { VITAL_LABELS } from '@/lib/vitals'

/** ABSTAIN: full-width magenta card. The system can't assess; a nurse looks now. */
export function AbstainCard({ result }: { result: TriageResult }) {
  const missing = (Object.keys(result.vitals.readings) as VitalName[])
    .filter((n) => result.vitals.readings[n].state === 'missing' || result.vitals.readings[n].state === 'implausible')
    .map((n) => VITAL_LABELS[n].label)
  const unique = [...new Set(missing.map((m) => (m.startsWith('BP') ? 'BP' : m)))]
  const complaintMissing = result.text.is_junk || !result.gate.assessable
  return (
    <motion.section
      role="alert"
      initial={{ scale: 0.97, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={springs.ui}
      className="rounded-[14px] border-2 border-abstain bg-abstain/12 p-5"
      style={{ boxShadow: '0 0 60px -20px var(--color-abstain)' }}
    >
      <div className="flex items-center gap-4">
        <span className="grid size-16 place-items-center rounded-xl bg-abstain text-bg">
          <Hand aria-hidden className="size-8" />
        </span>
        <div>
          <p className="font-display text-2xl font-semibold text-abstain">Cannot assess: send to nurse now</p>
          <p className="text-sm text-muted">Target: within 5 min · ABSTAIN</p>
        </div>
      </div>
      <p className="mt-4 text-sm">{result.decision.reason}</p>
      {(complaintMissing || unique.length > 0) && (
        <div className="mt-3 text-sm">
          <p className="font-medium">What's missing</p>
          <ul className="mt-1 list-inside list-disc text-muted">
            {complaintMissing && <li>A complaint with clinical content (got “{result.text.original || 'blank'}”)</li>}
            {unique.length > 0 && <li>Vitals: {unique.join(', ')}</li>}
          </ul>
        </div>
      )}
    </motion.section>
  )
}
