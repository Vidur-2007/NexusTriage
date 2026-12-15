import type { ShapItem } from '@/api/types'

/** Signed contributions to P(emergency) (log-odds): orange pushes towards emergency, blue away. */
export function ShapBars({ items, limit }: { items: ShapItem[]; limit?: number }) {
  if (!items.length) return <p className="text-sm text-muted">No model contributions for this case.</p>
  const shown = [...items].sort((a, b) => Math.abs(b.value) - Math.abs(a.value)).slice(0, limit)
  const max = Math.max(...shown.map((s) => Math.abs(s.value)), 0.01)
  return (
    <ul className="space-y-1.5" aria-label="Feature contributions">
      {shown.map((s) => {
        const pct = (Math.abs(s.value) / max) * 50
        const up = s.value >= 0
        return (
          <li key={s.feature} className="grid grid-cols-[minmax(0,11rem)_1fr_3.5rem] items-center gap-3 text-sm">
            <span className="truncate" title={s.feature}>{s.feature}</span>
            <span className="relative h-2.5 rounded-full bg-white/5" aria-hidden>
              <span className="absolute inset-y-0 left-1/2 w-px bg-hairline" />
              <span
                className={up ? 'absolute inset-y-0 left-1/2 rounded-r-full bg-l2' : 'absolute inset-y-0 right-1/2 rounded-l-full bg-l5'}
                style={{ width: `${pct}%` }}
              />
            </span>
            <span className={`tabular text-right text-xs ${up ? 'text-l2' : 'text-l5'}`}>
              {up ? '+' : '−'}
              {Math.abs(s.value).toFixed(2)}
            </span>
          </li>
        )
      })}
    </ul>
  )
}
