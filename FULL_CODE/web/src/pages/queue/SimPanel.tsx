import { useSimulation } from '@/api/hooks'
import { RaceBars } from '@/components/RaceBars'
import { LEVELS, type LevelKey } from '@/design/levels'
import { cn } from '@/lib/cn'
import { Timeline } from './Timeline'

const KEYS: LevelKey[] = ['1', '2', 'ABSTAIN', '3', '4', '5']

/** FCFS vs Nexus for one day (Part C's simulator), including the honest cost to Level 5. */
export function SimPanel({ date }: { date: string }) {
  const { data, isPending, isError, error } = useSimulation(date)
  if (isPending) return <div className="space-y-3"><div className="skeleton h-24" /><div className="skeleton h-40" /></div>
  if (isError || !data) return <p className="text-sm text-l2">Simulation unavailable{error instanceof Error ? `: ${error.message}` : ''}.</p>
  const { fcfs, nexus } = data
  const saved = fcfs.emergency_wait_median_min - nexus.emergency_wait_median_min
  return (
    <div className="space-y-6">
      <div>
        <h3 className="text-xs font-medium uppercase tracking-wider text-muted">Emergency wait, median</h3>
        <p className="mt-1 text-sm">{saved > 0 ? <>Nexus sees emergencies <strong className="tabular text-l4">{saved.toFixed(0)} min sooner</strong> ({nexus.n_patients} patients, 2 doctors).</> : 'No difference on this day.'}</p>
        <div className="mt-3"><RaceBars rows={[{ label: 'First come, first served', value: fcfs.emergency_wait_median_min, color: 'var(--color-muted)' }, { label: 'Nexus', value: nexus.emergency_wait_median_min, color: 'var(--color-accent)' }]} /></div>
        <p className="tabular mt-2 text-xs text-muted">p90: FCFS {fcfs.emergency_wait_p90_min.toFixed(0)} min · Nexus {nexus.emergency_wait_p90_min.toFixed(0)} min · all patients p90: {fcfs.all_wait_p90_min.toFixed(0)} → {nexus.all_wait_p90_min.toFixed(0)} min</p>
      </div>
      <div>
        <h3 className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">Median wait by level</h3>
        <table className="tabular w-full text-sm">
          <thead className="text-xs text-muted"><tr><th className="py-1 text-left font-medium">Level</th><th className="text-right font-medium">FCFS</th><th className="text-right font-medium">Nexus</th><th className="text-right font-medium">Change</th></tr></thead>
          <tbody>
            {KEYS.filter((k) => k in fcfs.wait_by_level_median_min || k in nexus.wait_by_level_median_min).map((k) => {
              const a = fcfs.wait_by_level_median_min[k] ?? 0
              const b = nexus.wait_by_level_median_min[k] ?? 0
              const d = b - a
              return (
                <tr key={k} className="border-t hairline">
                  <td className="py-1.5" style={{ color: LEVELS[k].color }}>{k === 'ABSTAIN' ? 'Nurse now' : `Level ${k}`}</td>
                  <td className="text-right">{a.toFixed(0)}</td>
                  <td className="text-right">{b.toFixed(0)}</td>
                  <td className={cn('text-right', d > 0 ? 'text-l2' : 'text-l4')}>{d > 0 ? '+' : ''}{d.toFixed(0)} min</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-muted">The honest cost: Level 5 patients wait longer so emergencies don't. Orange = waits more than under FCFS.</p>
      </div>
      <Timeline fcfs={fcfs} nexus={nexus} />
    </div>
  )
}
