import { Gavel } from 'lucide-react'
import { motion } from 'motion/react'
import type { RuleFloor } from '@/api/types'
import { levelMeta } from '@/design/levels'
import { durations, easeOutExpo } from '@/design/motion'
import { useT } from '@/i18n'

/** Shown first on the result card whenever a hard rule fired. The floor no model can lower. */
export function RuleBanner({ floor }: { floor: RuleFloor }) {
  const t = useT()
  if (!floor.hits.length) return null
  const meta = levelMeta(floor.max_allowed_level)
  const sorted = [...floor.hits].sort((a, b) => a.max_level - b.max_level)
  return (
    <motion.section
      aria-label={t('rule.fired')}
      initial={{ opacity: 0, x: -12 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ duration: durations.small, ease: easeOutExpo }}
      className="rounded-[14px] border-l-4 bg-raised p-4"
      style={{ borderColor: meta.color }}
    >
      <p className="flex items-center gap-2 text-sm font-semibold" style={{ color: meta.color }}>
        <Gavel aria-hidden className="size-4" />
        {floor.level1_fired ? t('rule.l1') : t('rule.atLeast', { n: floor.max_allowed_level })}
      </p>
      <ul className="mt-2 space-y-1 text-sm">
        {sorted.map((h) => (
          <li key={h.rule_id + h.reason} className="flex flex-wrap items-baseline gap-x-2">
            <span>{h.reason}</span>
            <span className="tabular text-xs text-muted">
              {h.primer_ref} · {h.rule_id}
            </span>
          </li>
        ))}
      </ul>
    </motion.section>
  )
}
