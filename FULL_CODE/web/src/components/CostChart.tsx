import { Check } from 'lucide-react'
import type { Decision } from '@/api/types'
import { levelMeta } from '@/design/levels'

const ORDER = ['1', '2', '3', '4', '5', 'ABSTAIN']

/** Expected cost per allowed option (decide.py); the chosen option is marked. Lower is better. */
export function CostChart({ decision }: { decision: Decision }) {
  const entries = ORDER.filter((k) => k in decision.expected_costs).map((k) => [k, decision.expected_costs[k]!] as const)
  if (!entries.length) return <p className="text-sm text-muted">No cost comparison: {decision.reason}</p>
  const max = Math.max(...entries.map(([, v]) => v), 0.01)
  const chosen = String(decision.level)
  return (
    <figure>
      <ul className="space-y-1.5">
        {entries.map(([k, v]) => {
          const meta = levelMeta(k)
          const isChosen = k === chosen
          return (
            <li key={k} data-chosen={isChosen || undefined} className="grid grid-cols-[5.5rem_1fr_3.5rem] items-center gap-3 text-sm">
              <span className="flex items-center gap-1.5" style={{ color: meta.color }}>
                {isChosen ? <Check aria-label="chosen" className="size-3.5" /> : <span className="size-3.5" />}
                {k === 'ABSTAIN' ? 'Nurse' : `Level ${k}`}
              </span>
              <span className="h-2.5 rounded-full bg-white/5" aria-hidden>
                <span
                  className="block h-full rounded-full transition-[width] duration-200"
                  style={{ width: `${Math.max((v / max) * 100, 2)}%`, backgroundColor: meta.color, opacity: isChosen ? 1 : 0.4 }}
                />
              </span>
              <span className={`tabular text-right text-xs ${isChosen ? 'text-text' : 'text-muted'}`}>{v.toFixed(2)}</span>
            </li>
          )
        })}
      </ul>
      <figcaption className="mt-2 text-xs text-muted">{decision.reason}</figcaption>
    </figure>
  )
}
