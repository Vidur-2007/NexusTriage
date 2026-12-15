import { motion, useInView, useReducedMotion } from 'motion/react'
import { useRef } from 'react'
import { easeOutExpo } from '@/design/motion'

interface Row {
  label: string
  value: number
  color: string
}

/** Two (or more) horizontal bars that race to their value when in view; the shorter wait wins. */
export function RaceBars({ rows, unit = 'min', duration = 1.6 }: { rows: Row[]; unit?: string; duration?: number }) {
  const ref = useRef<HTMLUListElement>(null)
  const inView = useInView(ref, { once: true })
  const reduced = useReducedMotion()
  const max = Math.max(...rows.map((r) => r.value), 1)
  return (
    <ul ref={ref} className="space-y-3">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="mb-1 flex items-baseline justify-between text-sm">
            <span>{r.label}</span>
            <span className="tabular font-semibold">{r.value.toFixed(r.value < 10 ? 1 : 0)} {unit}</span>
          </div>
          <div className="h-3 overflow-hidden rounded-full bg-white/5">
            <motion.div
              className="h-full rounded-full"
              style={{ backgroundColor: r.color }}
              initial={{ width: reduced ? `${(r.value / max) * 100}%` : '0%' }}
              animate={inView ? { width: `${Math.max((r.value / max) * 100, 1.5)}%` } : undefined}
              transition={{ duration: reduced ? 0 : duration * (r.value / max), ease: easeOutExpo }}
            />
          </div>
        </li>
      ))}
    </ul>
  )
}
