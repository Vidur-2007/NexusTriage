import { Hand } from 'lucide-react'
import { motion } from 'motion/react'
import type { TriageResult, VitalName } from '@/api/types'
import { springs } from '@/design/motion'
import { useLabels } from '@/i18n/labels'

/** ABSTAIN: full-width magenta card. The system can't assess; a nurse looks now. */
export function AbstainCard({ result }: { result: TriageResult }) {
  const { t, vital } = useLabels()
  const missing = (Object.keys(result.vitals.readings) as VitalName[])
    .filter((n) => result.vitals.readings[n].state === 'missing' || result.vitals.readings[n].state === 'implausible')
    .map((n) => (n.startsWith('bp_') ? t('vital.bp') : vital(n)))
  const unique = [...new Set(missing)]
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
          <p className="font-display text-2xl font-semibold text-abstain">{t('abstain.title')}</p>
          <p className="text-sm text-muted">{t('abstain.target')}</p>
        </div>
      </div>
      <p className="mt-4 text-sm">{result.decision.reason}</p>
      {(complaintMissing || unique.length > 0) && (
        <div className="mt-3 text-sm">
          <p className="font-medium">{t('abstain.missing')}</p>
          <ul className="mt-1 list-inside list-disc text-muted">
            {complaintMissing && <li>{t('abstain.complaint', { text: result.text.original || t('abstain.blank') })}</li>}
            {unique.length > 0 && <li>{t('abstain.vitals', { list: unique.join(', ') })}</li>}
          </ul>
        </div>
      )}
    </motion.section>
  )
}
