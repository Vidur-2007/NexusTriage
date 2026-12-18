/**
 * One policy's room for the side-by-side replay (F23): the waiting room as dots in level lanes and the
 * doctors' desks, drawn on one canvas by `draw(t)` (called by the page's animation loop, not by React),
 * plus the live counters (React, refreshed a few times a second).
 */
import { useCallback, useEffect, useImperativeHandle, useMemo, useRef, type Ref } from 'react'
import type { ReplayRow } from '@/api/features/l3-replay'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { assignDoctors, counters, inConsult, LANES, waitingByLane, type Lane } from './counters'

export interface PanelHandle { draw: (t: number) => void }

const LANE_H = 34
const DOT = 6 // dot pitch, px
const PAD = 8
const LABEL_W = 46
const HEIGHT = LANES.length * LANE_H + PAD * 2
const VAR: Record<Lane, string> = { '1': '--color-l1', ABSTAIN: '--color-abstain', '2': '--color-l2', '3': '--color-l3', '4': '--color-l4', '5': '--color-l5' }

function palette() {
  const css = getComputedStyle(document.documentElement)
  const v = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback
  return {
    lane: Object.fromEntries(LANES.map((l) => [l, v(VAR[l], '#888')])) as Record<Lane, string>,
    muted: v('--color-muted', '#8a93a6'),
    text: v('--color-text', '#e8ecf3'),
    track: v('--color-track-strong', 'rgba(128,128,128,0.15)'),
  }
}

const fmtMin = (m: number | null) => (m == null ? '—' : m < 10 ? m.toFixed(1) : m.toFixed(0))

export function ReplayPanel({ title, rows, doctors, t, other, ref }: { title: string; rows: ReplayRow[]; doctors: number; t: number; other?: ReplayRow[]; ref?: Ref<PanelHandle> }) {
  const tr = useT()
  const canvas = useRef<HTMLCanvasElement>(null)
  const size = useRef({ w: 0, dpr: 1 })
  const colors = useRef<ReturnType<typeof palette> | null>(null)
  const slots = useMemo(() => assignDoctors(rows, doctors), [rows, doctors])
  const laneLabel = useCallback((l: Lane) => (l === 'ABSTAIN' ? tr('f.replay.lane.nurse') : `L${l}`), [tr])

  const draw = useCallback(
    (now: number) => {
      const el = canvas.current
      const ctx = el?.getContext('2d')
      if (!el || !ctx || !size.current.w) return
      const c = (colors.current ??= palette())
      const { w, dpr } = size.current
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, w, HEIGHT)
      const deskW = Math.min(170, Math.max(110, w * 0.26))
      const roomW = w - deskW - PAD * 3 - LABEL_W
      const cols = Math.max(1, Math.floor(roomW / DOT))
      const perLane = cols * Math.floor((LANE_H - 6) / DOT)
      const lanes = waitingByLane(rows, now)
      ctx.font = '11px ui-monospace, SFMono-Regular, Menlo, monospace'
      ctx.textBaseline = 'middle'
      LANES.forEach((lane, i) => {
        const y0 = PAD + i * LANE_H
        ctx.fillStyle = c.track
        ctx.fillRect(PAD + LABEL_W, y0 + 1, roomW, LANE_H - 2)
        ctx.fillStyle = c.lane[lane]
        ctx.fillText(laneLabel(lane), PAD, y0 + LANE_H / 2)
        const people = lanes[lane]
        const shown = Math.min(people.length, perLane - (people.length > perLane ? cols : 0))
        for (let k = 0; k < shown; k++) {
          const x = PAD + LABEL_W + 4 + (k % cols) * DOT
          const y = y0 + 6 + Math.floor(k / cols) * DOT
          ctx.beginPath()
          ctx.arc(x, y, 2.3, 0, Math.PI * 2)
          ctx.fill()
        }
        if (shown < people.length) {
          ctx.fillStyle = c.text
          ctx.textAlign = 'right'
          ctx.fillText(`+${people.length - shown}`, PAD + LABEL_W + roomW - 4, y0 + LANE_H - 9)
          ctx.textAlign = 'left'
        }
      })
      // Doctors' desks
      const x0 = w - deskW - PAD
      const gap = 6
      const deskH = Math.min(44, (HEIGHT - PAD * 2 - gap * (doctors - 1)) / doctors)
      inConsult(rows, slots, doctors, now).forEach((r, d) => {
        const y = PAD + d * (deskH + gap)
        ctx.strokeStyle = c.track
        ctx.lineWidth = 1
        ctx.strokeRect(x0 + 0.5, y + 0.5, deskW - 1, deskH - 1)
        ctx.fillStyle = c.muted
        ctx.fillText(tr('f.replay.doctor', { n: d + 1 }), x0 + 8, y + Math.min(12, deskH / 2))
        if (!r) return
        const lane = (LANES as readonly string[]).includes(r.level) ? (r.level as Lane) : '3'
        ctx.fillStyle = c.lane[lane]
        ctx.beginPath()
        ctx.arc(x0 + deskW - 14, y + Math.min(12, deskH / 2), 5, 0, Math.PI * 2)
        ctx.fill()
        if (deskH >= 24) {
          const frac = Math.min(1, Math.max(0, (now - r.start_min) / Math.max(0.01, r.end_min - r.start_min)))
          ctx.fillRect(x0 + 8, y + deskH - 9, (deskW - 16) * frac, 3)
        }
      })
    },
    [rows, slots, doctors, laneLabel, tr],
  )

  useImperativeHandle(ref, () => ({ draw }), [draw])

  useEffect(() => {
    const el = canvas.current
    if (!el) return
    const fit = () => {
      const w = el.parentElement?.clientWidth ?? 0
      const dpr = window.devicePixelRatio || 1
      size.current = { w, dpr }
      el.width = Math.round(w * dpr)
      el.height = Math.round(HEIGHT * dpr)
      el.style.width = `${w}px`
      el.style.height = `${HEIGHT}px`
      colors.current = null
      draw(t)
    }
    fit()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(fit)
    if (el.parentElement) ro.observe(el.parentElement)
    return () => ro.disconnect()
    // t is read only for the first paint after a resize; the loop repaints on every frame.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draw])

  const c = counters(rows, t)
  const o = other ? counters(other, t) : null
  const l5Worse = o && c.level5Median != null && o.level5Median != null && c.level5Median > o.level5Median + 0.5
  const pct = (x: number | null) => (x == null ? '—' : `${Math.round(x * 100)}%`)

  return (
    <section aria-label={title} className="rounded-[14px] border hairline bg-surface/60 p-4">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 className="font-display text-lg font-semibold">{title}</h2>
        <p className="tabular text-sm text-muted">{tr('f.replay.seen', { seen: c.seen, arrived: c.arrived })}</p>
      </div>
      <div className="w-full">
        <canvas ref={canvas} role="img" aria-label={tr('f.replay.canvas', { title, waiting: c.arrived - c.seen, doctors })} />
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        <Stat label={tr('f.replay.c.emWaiting')} value={String(c.emergenciesWaiting)} warn={c.emergenciesWaiting > 0} />
        <Stat label={tr('f.replay.c.longest')} value={c.longestEmergencyWait == null ? '—' : tr('f.replay.min', { n: fmtMin(c.longestEmergencyWait) })} warn={(c.longestEmergencyWait ?? 0) > 15} />
        <Stat label={tr('f.replay.c.within')} value={pct(c.emergencyWithinTarget)} />
        <Stat label={tr('f.replay.c.l5')} value={c.level5Median == null ? '—' : tr('f.replay.min', { n: fmtMin(c.level5Median) })} cost={!!l5Worse} />
      </dl>
    </section>
  )
}

function Stat({ label, value, warn, cost }: { label: string; value: string; warn?: boolean; cost?: boolean }) {
  return (
    <div className={cn('rounded-lg border hairline px-3 py-2', cost && 'border-l2/50 bg-l2/8')} data-cost={cost || undefined}>
      <dt className="text-[11px] leading-tight text-muted">{label}</dt>
      <dd className={cn('tabular mt-0.5 font-medium', warn && 'text-l1', cost && 'text-l2')}>{value}</dd>
    </div>
  )
}
