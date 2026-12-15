import type { SimilarCase } from '@/api/types'
import { LevelBadge } from './LevelBadge'

export function SimilarCases({ cases }: { cases: SimilarCase[] }) {
  if (!cases.length) return null
  return (
    <ul className="space-y-2">
      {cases.map((c) => (
        <li key={c.visit_id} className="flex items-start gap-3 text-sm">
          <LevelBadge level={c.level} size="sm" />
          <span className="min-w-0 flex-1">
            <span className="block truncate">{c.complaint}</span>
            <span className="tabular text-xs text-muted">
              {c.visit_id} · similarity {c.similarity.toFixed(2)}
              {c.red_flags.length ? ` · ${c.red_flags.join(', ')}` : ''}
            </span>
          </span>
        </li>
      ))}
    </ul>
  )
}
