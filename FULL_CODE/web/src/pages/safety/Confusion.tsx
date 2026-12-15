import type { Score } from '@/api/types'
import { LEVELS, type LevelKey } from '@/design/levels'

const TRUE = ['1', '2', '3', '4', '5']
const PRED = ['1', '2', '3', '4', '5', 'ABSTAIN']

/** True × predicted counts (incl. ABSTAIN). Cell shade by row share; red frame = under-triaged emergency. */
export function Confusion({ matrix }: { matrix: Score['confusion_true_by_pred'] }) {
  return (
    <div className="overflow-x-auto">
      <table className="tabular w-full min-w-[30rem] table-fixed border-separate border-spacing-1 text-sm">
        <caption className="sr-only">Confusion matrix, rows true level, columns predicted level</caption>
        <thead>
          <tr>
            <th scope="col" className="w-24 text-left text-xs font-normal text-muted">true ↓ / pred →</th>
            {PRED.map((p) => (
              <th key={p} scope="col" className="pb-1 text-xs font-medium" style={{ color: LEVELS[p as LevelKey].color }}>
                {p === 'ABSTAIN' ? 'Nurse' : `L${p}`}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {TRUE.map((t) => {
            const row = matrix[t] ?? {}
            const total = Object.values(row).reduce((a, b) => a + b, 0) || 1
            return (
              <tr key={t}>
                <th scope="row" className="pr-2 text-left text-xs font-medium" style={{ color: LEVELS[t as LevelKey].color }}>L{t}</th>
                {PRED.map((p) => {
                  const n = row[p] ?? 0
                  const share = n / total
                  const correct = p === t
                  const missed = Number(t) <= 2 && p !== 'ABSTAIN' && Number(p) > 2 && n > 0
                  return (
                    <td
                      key={p}
                      title={`true L${t}, predicted ${p}: ${n} (${(share * 100).toFixed(1)}% of row)`}
                      className="h-11 rounded-md text-center"
                      style={{
                        backgroundColor: `color-mix(in oklab, ${correct ? 'var(--color-l4)' : 'var(--color-accent)'} ${Math.round(share * 85)}%, var(--color-raised))`,
                        outline: missed ? '2px solid var(--color-l1)' : undefined,
                        outlineOffset: -2,
                      }}
                    >
                      {n.toLocaleString()}
                    </td>
                  )
                })}
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-muted">Green diagonal = exact level. Red frame = a true emergency (L1/L2) predicted L3–5: the costliest mistake.</p>
    </div>
  )
}
