import { ArrowRight } from 'lucide-react'
import type { Counterfactual } from '@/api/types'
import { LevelBadge } from './LevelBadge'

export function CounterfactualList({ items, limit }: { items: Counterfactual[]; limit?: number }) {
  if (!items.length) return null
  return (
    <ul className="space-y-2">
      {items.slice(0, limit).map((c) => (
        <li key={c.change} className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted">If</span>
          <span className="tabular rounded bg-raised px-1.5 py-0.5">{c.change}</span>
          <ArrowRight aria-hidden className="size-3.5 text-muted" />
          <LevelBadge level={c.new_level} size="sm" />
          {c.note && <span className="text-xs text-muted">({c.note})</span>}
        </li>
      ))}
    </ul>
  )
}
