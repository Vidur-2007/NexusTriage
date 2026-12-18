import { BellRing, History, Square, Wifi, WifiOff } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { ApiError, request } from '@/api/client'
import { useCallNext, useTokens } from '@/api/features/l2-tokens'
import { fmtMinutes, liveVars, useL2Live, useReassess, useWaitAccuracy, useWaits, type BacktestSummary } from '@/api/features/l2-waits'
import { keys, useQueue, useReplayStatus, useStartReplay } from '@/api/hooks'
import type { ReplayStatus } from '@/api/types'
import { useQueueStream } from '@/api/ws'
import { SimulatedTag } from '@/components/SimulatedTag'
import { Button } from '@/components/ui/button'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useUi } from '@/store/ui'
import { QueueLanes } from './queue/QueueLanes'
import { SimPanel } from './queue/SimPanel'

const SPEEDS = [30, 60, 120] as const
/** While a replay runs the queue clock moves `speed` times faster; WebSocket events only carry the
 *  item that changed, so re-read the whole queue to keep every row's wait and overdue flag current. */
const REFRESH_MS = 3000
const FIRST_DAY = '2026-08-01'
const LAST_DAY = '2026-08-29'

/** Backtest MAE for the header: worst of Levels 1–3 (incl. nurse-now), then Level 4 and Level 5. */
function backtestVars(b: BacktestSummary) {
  const m = b.mae_by_level
  const l13 = Math.max(...['1', 'ABSTAIN', '2', '3'].map((k) => m[k] ?? 0))
  const f = (v: number | undefined) => (v === undefined ? '–' : v < 10 ? v.toFixed(1) : String(Math.round(v)))
  return { l13: f(l13), l4: f(m['4']), l5: f(m['5']) }
}

export function Component() {
  const queue = useQueue()
  const stream = useQueueStream()
  const [date, setDate] = useState('2026-08-25')
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(60)
  const start = useStartReplay()
  const status = useReplayStatus()
  const replay: ReplayStatus | undefined = status.data

  const t = useT()
  const role = useUi((s) => s.role)
  useL2Live()
  const waits = useWaits()
  const accuracy = useWaitAccuracy()
  const reassess = useReassess()
  const tokens = useTokens()
  const callNext = useCallNext()
  const [params, setParams] = useSearchParams()
  const recheckOnly = params.get('filter') === 'recheck'

  const items = queue.data ?? []
  const dueIds = new Set(reassess.data?.due.map((d) => d.visit_id) ?? [])
  const shown = recheckOnly ? items.filter((i) => dueIds.has(i.visit_id)) : items
  const overdue = items.filter((i) => i.overdue).length
  const running = replay?.status === 'running'
  const avg = waits.data?.average_p50_min
  const backtest = waits.data?.backtest

  const call = (room: string) =>
    callNext.mutate(
      { room, role },
      {
        onSuccess: (r) => toast.success(t('f.tokens.called', { token: r.token, room: r.room })),
        onError: (e) => toast.error(e instanceof ApiError && e.status === 404 ? t('f.tokens.callNextNone') : String(e.message)),
      },
    )
  const setFilter = (recheck: boolean) => setParams(recheck ? { filter: 'recheck' } : {}, { replace: true })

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
          toast.success(t('f.queue.replaying', { date, speed }), { description: t('f.queue.replayingHint') })
        },
        onError: () => toast.error(t('f.queue.replayNeedsData')),
      },
    )
  const stop = () =>
    request('/queue/replay', { method: 'DELETE' })
      .then(() => status.refetch())
      .catch(() => toast.error(t('f.queue.replayStopFailed')))

  return (
    <div className="mx-auto max-w-[1440px]">
      <header className="mb-6 flex flex-wrap items-center gap-3">
        <h1 className="mr-auto font-display text-3xl font-semibold tracking-tight">{t('f.queue.title')}</h1>
        <span className={cn('flex items-center gap-1.5 text-xs', stream === 'live' ? 'text-l4' : 'text-muted')} aria-live="polite">
          {stream === 'live' ? <Wifi aria-hidden className="size-3.5" /> : <WifiOff aria-hidden className="size-3.5" />}
          {stream === 'live' ? t('f.queue.live') : stream === 'connecting' ? t('f.queue.connecting') : t('f.queue.reconnecting')}
        </span>
        <span className="tabular text-sm text-muted">{t('f.queue.waiting', { n: items.length })}{overdue > 0 && <> · <span className="text-l1">{t('f.queue.overdue', { n: overdue })}</span></>}</span>
        {avg != null && (
          <p className="tabular w-full text-sm text-muted" data-testid="l2-wait-header">
            {t('f.waits.header', { min: fmtMinutes(avg) })}
            {backtest && (
              <span title={t('f.waits.backtestHint', { dates: backtest.dates.join(', ') })}>
                {' · '}
                {t('f.waits.backtest', backtestVars(backtest))}{' '}
                <SimulatedTag tooltip={t('f.waits.simulatedDay')} className="align-middle" />
              </span>
            )}
          </p>
        )}
        {waits.data?.model && (
          <p className="tabular w-full text-xs text-muted" data-testid="l2-wait-model" title={waits.data.model.reason}>
            {t(waits.data.model.version === 'v2' ? 'f.waits.modelV2' : 'f.waits.modelV1')} · {waits.data.model.reason}
            {' · '}
            {accuracy.data && accuracy.data.n > 0 ? t('f.waits.live', liveVars(accuracy.data)) : t('f.waits.liveNone')}
          </p>
        )}
      </header>

      <section aria-label={t('f.queue.callNext')} className="mb-6 flex flex-wrap items-center gap-2">
        <BellRing aria-hidden className="size-5 text-accent" />
        {(tokens.data?.rooms ?? []).map((room) => {
          const suggested = tokens.data?.suggested_room === room
          return (
            <Button
              key={room}
              variant={suggested ? 'primary' : 'secondary'}
              onClick={() => call(room)}
              disabled={callNext.isPending}
              title={suggested ? t('f.tokens.suggestedHint') : undefined}
              data-suggested={suggested || undefined}
            >
              {t('f.tokens.callNext', { room })}
              {suggested && <span className="rounded-full bg-bg/25 px-1.5 text-[10px] uppercase tracking-wide">{t('f.tokens.suggested')}</span>}
            </Button>
          )
        })}
        {tokens.data && <SimulatedTag tooltip={t('f.tokens.roomsSimulated')} />}
        <div role="radiogroup" aria-label={t('f.reassess.chip')} className="ml-auto flex gap-1.5">
          <button role="radio" aria-checked={!recheckOnly} onClick={() => setFilter(false)} className={cn('rounded-full border hairline px-3 py-1 text-xs', !recheckOnly ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
            {t('f.reassess.chipAll')}
          </button>
          <button role="radio" aria-checked={recheckOnly} onClick={() => setFilter(true)} className={cn('tabular rounded-full border px-3 py-1 text-xs', recheckOnly ? 'border-l3 bg-l3 text-bg' : 'border-l3/50 text-l3 hover:bg-l3/15')}>
            {t('f.reassess.chip')} ({dueIds.size})
          </button>
        </div>
      </section>

      <section aria-label={t('f.queue.replayDay')} className="mb-6 flex flex-wrap items-end gap-3 rounded-[14px] border hairline bg-surface/60 p-4">
        <History aria-hidden className="mb-2.5 size-5 text-accent" />
        <label className="text-xs text-muted">
          {t('f.queue.day')}
          <input type="date" min={FIRST_DAY} max={LAST_DAY} value={date} onChange={(e) => setDate(e.target.value)} className="tabular mt-1 block h-10 rounded-lg border hairline bg-surface px-3 text-sm text-text [color-scheme:inherit]" />
        </label>
        <div className="text-xs text-muted">
          {t('f.queue.speed')}
          <div role="radiogroup" aria-label={t('f.queue.replaySpeed')} className="mt-1 flex rounded-lg border hairline p-1">
            {SPEEDS.map((s) => (
              <button key={s} role="radio" aria-checked={speed === s} onClick={() => setSpeed(s)} className={cn('tabular rounded-md px-3 py-1.5 text-sm', speed === s ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
                {s}×
              </button>
            ))}
          </div>
        </div>
        <Button variant="primary" onClick={startReplay} disabled={start.isPending}>{t('f.queue.replayThisDay')}</Button>
        {running && <Button onClick={stop}><Square aria-hidden className="size-3.5" /> {t('f.queue.stop')}</Button>}
        {replay && replay.status !== 'idle' && (
          <div className="ml-auto min-w-48 flex-1 sm:flex-none">
            <p className="tabular text-xs text-muted">
              {t('f.queue.replayProgress', { status: replay.status, done: replay.n_done, total: replay.n_total })}{replay.queue_time && <> · {t('f.queue.queueClock', { time: replay.queue_time.slice(11, 16) })}</>}
            </p>
            <div className="mt-1 h-1.5 rounded-full bg-track"><div className="h-full rounded-full bg-accent transition-[width]" style={{ width: `${replay.n_total ? (replay.n_done / replay.n_total) * 100 : 0}%` }} /></div>
          </div>
        )}
      </section>

      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_30rem]">
        <section aria-label={t('f.queue.lanes')} aria-busy={queue.isPending}>
          {queue.isPending ? <div className="space-y-2">{Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton h-12" />)}</div> : <QueueLanes items={shown} />}
        </section>
        <aside aria-label={t('f.queue.simTitle', { date })} className="rounded-[14px] border hairline bg-surface/60 p-5 xl:sticky xl:top-20 xl:self-start">
          <h2 className="mb-4 font-display text-xl font-semibold">{t('f.queue.simTitle', { date })}</h2>
          <SimPanel date={date} />
        </aside>
      </div>
    </div>
  )
}
