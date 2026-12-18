import { History, Square, Wifi, WifiOff } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { request } from '@/api/client'
import { keys, useQueue, useReplayStatus, useStartReplay } from '@/api/hooks'
import type { ReplayStatus } from '@/api/types'
import { useQueueStream } from '@/api/ws'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/cn'
import { QueueLanes } from './queue/QueueLanes'
import { SimPanel } from './queue/SimPanel'

const SPEEDS = [30, 60, 120] as const
/** While a replay runs the queue clock moves `speed` times faster; WebSocket events only carry the
 *  item that changed, so re-read the whole queue to keep every row's wait and overdue flag current. */
const REFRESH_MS = 3000
const FIRST_DAY = '2026-08-01'
const LAST_DAY = '2026-08-29'

export function Component() {
  const queue = useQueue()
  const stream = useQueueStream()
  const [date, setDate] = useState('2026-08-25')
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(60)
  const start = useStartReplay()
  const status = useReplayStatus()
  const replay: ReplayStatus | undefined = status.data

  const items = queue.data ?? []
  const overdue = items.filter((i) => i.overdue).length
  const running = replay?.status === 'running'

  const qc = useQueryClient()
  useEffect(() => {
    void qc.invalidateQueries({ queryKey: keys.queue }) // on start, and once more when the replay ends
    if (!running) return
    const id = setInterval(() => void qc.invalidateQueries({ queryKey: keys.queue }), REFRESH_MS)
    return () => clearInterval(id)
  }, [running, qc])

  const startReplay = () =>
    start.mutate(
      { date, speed, clear: true },
      {
        onSuccess: () => {
          toast.success(`Replaying ${date} at ${speed}×`, { description: 'Arrivals stream into the queue as they happened' })
        },
        onError: () => toast.error('Replay needs the data pack on the server'),
      },
    )
  const stop = () =>
    request('/queue/replay', { method: 'DELETE' })
      .then(() => status.refetch())
      .catch(() => toast.error('Could not stop the replay'))

  return (
    <div className="mx-auto max-w-[1440px]">
      <header className="mb-6 flex flex-wrap items-center gap-3">
        <h1 className="mr-auto font-display text-3xl font-semibold tracking-tight">Live queue</h1>
        <span className={cn('flex items-center gap-1.5 text-xs', stream === 'live' ? 'text-l4' : 'text-muted')} aria-live="polite">
          {stream === 'live' ? <Wifi aria-hidden className="size-3.5" /> : <WifiOff aria-hidden className="size-3.5" />}
          {stream === 'live' ? 'live' : stream === 'connecting' ? 'connecting…' : 'reconnecting…'}
        </span>
        <span className="tabular text-sm text-muted">{items.length} waiting{overdue > 0 && <> · <span className="text-l1">{overdue} overdue</span></>}</span>
      </header>

      <section aria-label="Replay a day" className="mb-6 flex flex-wrap items-end gap-3 rounded-[14px] border hairline bg-surface/60 p-4">
        <History aria-hidden className="mb-2.5 size-5 text-accent" />
        <label className="text-xs text-muted">
          Day
          <input type="date" min={FIRST_DAY} max={LAST_DAY} value={date} onChange={(e) => setDate(e.target.value)} className="tabular mt-1 block h-10 rounded-lg border hairline bg-surface px-3 text-sm text-text [color-scheme:inherit]" />
        </label>
        <div className="text-xs text-muted">
          Speed
          <div role="radiogroup" aria-label="Replay speed" className="mt-1 flex rounded-lg border hairline p-1">
            {SPEEDS.map((s) => (
              <button key={s} role="radio" aria-checked={speed === s} onClick={() => setSpeed(s)} className={cn('tabular rounded-md px-3 py-1.5 text-sm', speed === s ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
                {s}×
              </button>
            ))}
          </div>
        </div>
        <Button variant="primary" onClick={startReplay} disabled={start.isPending}>Replay this day</Button>
        {running && <Button onClick={stop}><Square aria-hidden className="size-3.5" /> Stop</Button>}
        {replay && replay.status !== 'idle' && (
          <div className="ml-auto min-w-48 flex-1 sm:flex-none">
            <p className="tabular text-xs text-muted">
              {replay.status} · {replay.n_done}/{replay.n_total} arrivals{replay.queue_time && <> · queue clock {replay.queue_time.slice(11, 16)}</>}
            </p>
            <div className="mt-1 h-1.5 rounded-full bg-track"><div className="h-full rounded-full bg-accent transition-[width]" style={{ width: `${replay.n_total ? (replay.n_done / replay.n_total) * 100 : 0}%` }} /></div>
          </div>
        )}
      </section>

      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_30rem]">
        <section aria-label="Queue lanes" aria-busy={queue.isPending}>
          {queue.isPending ? <div className="space-y-2">{Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton h-12" />)}</div> : <QueueLanes items={items} />}
        </section>
        <aside aria-label="FCFS vs Nexus simulation" className="rounded-[14px] border hairline bg-surface/60 p-5 xl:sticky xl:top-20 xl:self-start">
          <h2 className="mb-4 font-display text-xl font-semibold">FCFS vs Nexus · {date}</h2>
          <SimPanel date={date} />
        </aside>
      </div>
    </div>
  )
}
