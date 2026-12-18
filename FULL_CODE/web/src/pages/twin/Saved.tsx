/** Saved scenarios (feature_records kind=scenario): pick up to three to compare side by side. */
import { Trash2 } from 'lucide-react'
import { useDeleteScenario, type SavedScenario } from '@/api/features/l3-twin'
import { useT, type MessageKey } from '@/i18n'
import { fmtMin } from './format'

export const MAX_COMPARE = 3

export function Saved({ items, picked, onPick, onLoad }: { items: SavedScenario[]; picked: number[]; onPick: (ids: number[]) => void; onLoad: (s: SavedScenario) => void }) {
  const t = useT()
  const del = useDeleteScenario()
  if (!items.length) return <p className="text-sm text-muted">{t('f.twin.noSaved')}</p>
  const chosen = items.filter((s) => picked.includes(s.id))
  const rows: { key: MessageKey; v: (s: SavedScenario) => string }[] = [
    { key: 'f.twin.k.emMedian', v: (s) => fmtMin(s.summary.emergency_median) },
    { key: 'f.twin.k.emP90', v: (s) => fmtMin(s.summary.emergency_p90) },
    { key: 'f.twin.k.allP90', v: (s) => fmtMin(s.summary.all_p90) },
    { key: 'f.twin.k.l5', v: (s) => fmtMin(s.summary.level5_median) },
    { key: 'f.twin.k.doctorHours', v: (s) => s.summary.doctor_hours.toFixed(1) },
    { key: 'f.twin.k.lastEnd', v: (s) => s.summary.last_consult_end },
    { key: 'f.twin.k.patients', v: (s) => String(s.summary.n_patients) },
    { key: 'f.twin.k.surge', v: (s) => fmtMin(s.summary.surge_wait_median) },
  ]
  return (
    <div className="space-y-3">
      <ul className="divide-y hairline rounded-lg border hairline">
        {items.map((s) => (
          <li key={s.id} className="flex items-center gap-3 px-3 py-2 text-sm">
            <input
              type="checkbox"
              aria-label={t('f.twin.compareOne', { name: s.scenario.name || `#${s.id}` })}
              checked={picked.includes(s.id)}
              disabled={!picked.includes(s.id) && picked.length >= MAX_COMPARE}
              onChange={(e) => onPick(e.target.checked ? [...picked, s.id] : picked.filter((p) => p !== s.id))}
            />
            <button type="button" onClick={() => onLoad(s)} className="min-w-0 flex-1 truncate text-left hover:text-accent" title={t('f.twin.load')}>
              <span className="font-medium">{s.scenario.name || `#${s.id}`}</span>
              <span className="ml-2 text-xs text-muted">{s.scenario.date} · {t(`f.twin.policy.${s.scenario.policy}`)} · {t('f.twin.docs', { n: s.scenario.doctors })}</span>
            </button>
            <span className="tabular text-xs text-muted">{t('f.twin.k.emP90')} {fmtMin(s.summary.emergency_p90)}</span>
            <button type="button" aria-label={t('f.twin.delete')} onClick={() => del.mutate(s.id)} className="text-muted hover:text-l1"><Trash2 className="size-4" /></button>
          </li>
        ))}
      </ul>
      {chosen.length > 0 && (
        <div className="overflow-x-auto">
          <table className="tabular w-full text-sm" aria-label={t('f.twin.compare')}>
            <thead className="text-left text-xs text-muted">
              <tr><th className="py-1 pr-3 font-medium" />{chosen.map((s) => <th key={s.id} className="px-3 py-1 font-medium">{s.scenario.name || `#${s.id}`}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.key} className="border-t hairline">
                  <td className="py-1 pr-3 text-muted">{t(r.key)}</td>
                  {chosen.map((s) => <td key={s.id} className="px-3 py-1">{r.v(s)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
