import { useSimulation } from '@/api/hooks'
import { RaceBars } from '@/components/RaceBars'
import { SplitWords } from '@/components/SplitWords'

const DAY = '2026-08-25'

/** Section 6: FCFS vs Nexus emergency waits from /api/simulation as two racing bars, honest about Level 5. */
export function QueueImpact() {
  const { data } = useSimulation(DAY)
  return (
    <section aria-label="Queue impact" className="mx-auto max-w-6xl px-6 py-32">
      <p className="mb-4 text-sm font-medium uppercase tracking-widest text-accent">Queue impact</p>
      <SplitWords text="Same doctors. Emergencies seen first." className="max-w-3xl font-display text-display-md font-semibold" />
      <div className="glass mt-14 grid gap-8 rounded-[14px] p-6 md:grid-cols-[1fr_18rem] md:p-8">
        <div>
          <p className="mb-5 text-sm text-muted">Median wait for a true emergency, one replayed OPD day ({DAY}), 2 doctors</p>
          {data ? (
            <RaceBars
              duration={2.4}
              rows={[
                { label: 'First come, first served', value: data.fcfs.emergency_wait_median_min, color: 'var(--color-muted)' },
                { label: 'Nexus Triage', value: data.nexus.emergency_wait_median_min, color: 'var(--color-accent)' },
              ]}
            />
          ) : <div className="skeleton h-20" />}
        </div>
        {data && (
          <div className="space-y-3 border-t hairline pt-6 text-sm md:border-l md:border-t-0 md:pl-8 md:pt-0">
            <p><span className="tabular text-2xl font-semibold">{data.nexus.n_patients}</span> <span className="text-muted">patients that day</span></p>
            <p className="text-muted">The honest cost: Level 5 waits <span className="tabular text-l2">{(data.nexus.wait_by_level_median_min['5'] ?? 0).toFixed(0)} min</span> instead of <span className="tabular">{(data.fcfs.wait_by_level_median_min['5'] ?? 0).toFixed(0)} min</span>. Nobody leaves unseen.</p>
            <a href="/queue" className="inline-block text-accent underline-offset-4 hover:underline">Replay the day →</a>
          </div>
        )}
      </div>
    </section>
  )
}
