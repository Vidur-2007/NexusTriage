import type { Explanation } from '@/api/types'
import { LEVELS, type LevelKey } from '@/design/levels'

/** Levels the conformal predictor can't rule out at 90% coverage. */
export function ConformalSet({ explanation }: { explanation: Explanation }) {
  const set = explanation.conformal_set
  if (!set.length) return <p className="text-sm text-muted">No conformal set (models not trained).</p>
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm">
      <span className="text-muted">Plausible levels (90%):</span>
      {set.map((s) => {
        const key = (s.includes('/') ? s.split('/')[0] : s) as LevelKey
        const color = LEVELS[key]?.color ?? 'var(--color-muted)'
        return (
          <span key={s} className="tabular rounded-full border px-2 py-0.5 text-xs" style={{ borderColor: color, color }}>
            {s === 'ABSTAIN' ? 'Nurse' : `L${s}`}
          </span>
        )
      })}
      <span className="text-muted">{set.length === 1 ? '· one level only: confident' : '· more than one: check closely'}</span>
    </p>
  )
}
