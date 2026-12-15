import { Pause, Play } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { SimResult } from '@/api/types'
import { LEVELS, levelKey } from '@/design/levels'

const OPD_START_HOUR = 8

function Track({ sim, label, now, span }: { sim: SimResult; label: string; now: number; span: number }) {
  const x = (m: number) => `${(m / span) * 100}%`
  const emergencies = sim.timeline_sample.filter((e) => e.level === 1 || e.level === 2 || e.level === '1' || e.level === '2')
  return (
    <div>
      <p className="mb-1 text-xs text-muted">{label}</p>
      <div className="relative h-10 overflow-hidden rounded-lg bg-white/[0.03]">
        {emergencies.map((e) => e.arrival_min <= now && (
          <span key={`w-${e.visit_id}`} className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-l1/50" style={{ left: x(e.arrival_min), width: x(Math.max(Math.min(e.start_min, now) - e.arrival_min, 0.5)) }} />
        ))}
        {sim.timeline_sample.map((e) => {
          if (e.start_min > now) return null
          const key = levelKey(String(e.level))
          const em = key === '1' || key === '2'
          return (
            <span
              key={e.visit_id}
              className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full"
              style={{ left: x(e.start_min), width: em ? 9 : 5, height: em ? 9 : 5, backgroundColor: LEVELS[key].color, opacity: em ? 1 : 0.55 }}
            />
          )
        })}
      </div>
    </div>
  )
}

/** Two tracks (FCFS, Nexus): dots at consult start, red lines = an emergency still waiting. Playable. */
export function Timeline({ fcfs, nexus }: { fcfs: SimResult; nexus: SimResult }) {
  const span = Math.max(...[...fcfs.timeline_sample, ...nexus.timeline_sample].map((e) => e.start_min), 60) + 5
  const [now, setNow] = useState(span)
  const [playing, setPlaying] = useState(false)
  const raf = useRef(0)
  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    const tick = (t: number) => {
      const dt = (t - last) / 1000
      last = t
      setNow((n) => {
        const next = n + dt * (span / 12)
        if (next >= span) {
          setPlaying(false)
          return span
        }
        return next
      })
      raf.current = requestAnimationFrame(tick)
    }
    raf.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf.current)
  }, [playing, span])
  const clock = new Date(2026, 0, 1, OPD_START_HOUR, Math.round(now))
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => {
            if (!playing && now >= span) setNow(0)
            setPlaying((p) => !p)
          }}
          className="grid size-8 place-items-center rounded-full border hairline hover:border-accent"
          aria-label={playing ? 'Pause timeline' : 'Play timeline'}
        >
          {playing ? <Pause className="size-3.5" /> : <Play className="size-3.5" />}
        </button>
        <span className="tabular text-sm">{clock.toTimeString().slice(0, 5)}</span>
        <span className="text-xs text-muted">first {fcfs.timeline_sample.length} patients of the day · dot = seen by a doctor</span>
      </div>
      <Track sim={fcfs} label="First come, first served" now={now} span={span} />
      <Track sim={nexus} label="Nexus priority" now={now} span={span} />
    </div>
  )
}
