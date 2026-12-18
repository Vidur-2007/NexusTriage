import { motion, useTransform, type MotionValue } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { useMotionLevel } from '@/lib/useMotionLevel'
import {
  INK,
  LEVEL_HEX,
  NET_EDGES,
  NET_NODES,
  QUEUE_LANES,
  beat,
  heroHeartPoints,
  humanPoints,
  networkPoints,
  pickLane,
  smoothstep,
  type Vec3,
} from './geometry'

/** Size a canvas to its CSS box at up to 2x device pixels; returns the CSS size. */
function fit(canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D): { w: number; h: number } {
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  const w = canvas.clientWidth
  const h = canvas.clientHeight
  canvas.width = w * dpr
  canvas.height = h * dpr
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  return { w, h }
}

/** Hero: a beating heart of emerald points turning above a scanning ring; leans towards the pointer. */
export function HeartCanvas({ className }: { className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const reduced = useMotionLevel('story') === 'reduced'
  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    const { heart, ring } = heroHeartPoints(3600, 420)
    let w = 0
    let h = 0
    let px = 0
    let py = 0
    let raf = 0
    let visible = true
    const draw = (t: number) => {
      ctx.clearRect(0, 0, w, h)
      const yaw = t * 25e-5 + px * 0.9
      const tilt = 0.18 + py * 0.4
      const cy = Math.cos(yaw)
      const sy = Math.sin(yaw)
      const ct = Math.cos(tilt)
      const st = Math.sin(tilt)
      const scale = Math.min(w, h) / 34
      const pump = 1 + 0.045 * beat(t)
      const scan = ((t * 18e-5) % 1) * 34 - 16
      const plot = (p: Vec3, isRing: boolean) => {
        const k = isRing ? 1 : pump
        const x = p[0] * k
        const y = p[1] * k
        const z = p[2] * k
        const rx = x * cy + z * sy
        const rz = -x * sy + z * cy
        const yy = y * ct - rz * st
        const zz = y * st + rz * ct
        const persp = 60 / (60 + zz)
        const lit = !isRing && Math.abs(p[1] - scan) < 1.1
        ctx.globalAlpha = isRing ? 0.45 : Math.max(0.25, Math.min(1, 0.7 - zz * 0.04))
        ctx.fillStyle = lit ? INK.lime : isRing ? INK.violet : INK.accent
        const size = lit ? 2.2 : isRing ? 1.3 : 1.7 * persp
        ctx.fillRect(w / 2 + rx * scale * persp, h * 0.42 + yy * scale * persp, size, size)
      }
      for (const p of heart) plot(p, false)
      for (const p of ring) plot(p, true)
      ctx.globalAlpha = 1
    }
    const loop = (t: number) => {
      draw(t)
      if (visible && !reduced) raf = requestAnimationFrame(loop)
    }
    const ro = new ResizeObserver(() => {
      ;({ w, h } = fit(canvas, ctx))
      if (reduced) draw(0)
    })
    ro.observe(canvas)
    const io = new IntersectionObserver(([entry]) => {
      visible = !!entry?.isIntersecting
      cancelAnimationFrame(raf)
      if (visible && !reduced) raf = requestAnimationFrame(loop)
    })
    io.observe(canvas)
    const onMove = (e: PointerEvent) => {
      const r = canvas.getBoundingClientRect()
      px = (e.clientX - r.left) / r.width - 0.5
      py = (e.clientY - r.top) / r.height - 0.5
    }
    window.addEventListener('pointermove', onMove)
    ;({ w, h } = fit(canvas, ctx))
    draw(0)
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      io.disconnect()
      window.removeEventListener('pointermove', onMove)
    }
  }, [reduced])
  return (
    <canvas
      ref={ref}
      className={className}
      role="img"
      aria-label="A heart drawn from thousands of emerald points, beating and turning slowly on a scanning ring"
    />
  )
}

/** A scrolling ECG trace in the hero's pulse card. */
export function PulseLine({ className }: { className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const reduced = useMotionLevel('story') === 'reduced'
  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    let raf = 0
    const wave = (ms: number) => beat(((ms % 857) + 857) % 857)
    const draw = (t: number) => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const w = canvas.clientWidth
      const h = canvas.clientHeight
      if (canvas.width !== w * dpr) {
        canvas.width = w * dpr
        canvas.height = h * dpr
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, w, h)
      ctx.strokeStyle = INK.accent
      ctx.lineWidth = 1.6
      ctx.beginPath()
      for (let x = 0; x <= w; x += 2) {
        const y = h * 0.75 - wave(t - (w - x) * 6) * h * 0.6
        if (x) ctx.lineTo(x, y)
        else ctx.moveTo(x, y)
      }
      ctx.stroke()
      if (!reduced) raf = requestAnimationFrame(draw)
    }
    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [reduced])
  return <canvas ref={ref} aria-hidden className={className} />
}

interface PlacedNode {
  id: string
  x: number
  y: number
  label: string
  level: number
  side: 'left' | 'centre' | 'right'
}

const POINTS = 2600

/** Scroll-driven: a scanned human figure of points dissolves into the symptom → checks → level network. */
export function HumanNetwork({ progress }: { progress: MotionValue<number> }) {
  const ref = useRef<HTMLCanvasElement>(null)
  const [nodes, setNodes] = useState<PlacedNode[]>([])
  const labelOpacity = useTransform(progress, [0.62, 0.78], [0, 1])
  const reduced = useMotionLevel('story') === 'reduced'
  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    const human = humanPoints(POINTS)
    const { pos, color } = networkPoints(POINTS)
    let w = 0
    let h = 0
    let scale = 1
    let cx = 0
    let cy = 0
    let raf = 0
    let visible = false
    const layout = () => {
      ;({ w, h } = fit(canvas, ctx))
      const wide = w >= 1024
      scale = wide ? Math.min(h / 50, w / 40) : Math.min(h / 64, w / 54)
      cx = wide ? w * 0.62 : w / 2
      cy = wide ? h / 2 : h * 0.34
      setNodes(NET_NODES.map((n) => ({ ...n, x: cx + n.x * scale, y: cy + n.y * scale })))
    }
    const draw = (t: number) => {
      const p = progress.get()
      const mix = reduced ? (p > 0.5 ? 1 : 0) : smoothstep(0.34, 0.74, p)
      ctx.clearRect(0, 0, w, h)
      const rot = (1 - mix) * (Math.sin(t * 4e-4) * 0.5 + p * 1.2)
      const c = Math.cos(rot)
      const s = Math.sin(rot)
      const scan = ((t * 16e-5) % 1) * 46 - 21
      const swirl = Math.sin(mix * Math.PI) * 3
      for (let i = 0; i < POINTS; i++) {
        const a = human[i]!
        const b = pos[i]!
        const rx = a[0] * c + a[2] * s
        const rz = -a[0] * s + a[2] * c
        const x = rx + (b[0] - rx) * mix + Math.cos(i) * swirl
        const y = a[1] + (b[1] - a[1]) * mix + Math.sin(i * 1.7) * swirl
        const z = rz + (b[2] - rz) * mix
        const persp = 50 / (50 + z)
        const lit = mix < 0.4 && Math.abs(a[1] - scan) < 0.7
        ctx.globalAlpha = Math.max(0.22, Math.min(1, 0.75 - z * 0.05))
        const levelColour = color[i]
        ctx.fillStyle = lit ? INK.lime : mix > 0.6 && levelColour ? levelColour : INK.accent
        const size = lit ? 2 : 1.5 * persp
        ctx.fillRect(cx + x * scale * persp, cy + y * scale * persp, size, size)
      }
      if (mix > 0.92) {
        ctx.globalAlpha = 1
        ctx.fillStyle = INK.lime
        NET_EDGES.forEach(([from, to], k) => {
          const f = (((t * 35e-5 + k * 0.37) % 1) + 1) % 1
          ctx.beginPath()
          ctx.arc(cx + (from.x + (to.x - from.x) * f) * scale, cy + (from.y + (to.y - from.y) * f) * scale, 2.6, 0, 7)
          ctx.fill()
        })
      }
      ctx.globalAlpha = 1
      if (visible && !reduced) raf = requestAnimationFrame(draw)
    }
    const ro = new ResizeObserver(() => {
      layout()
      draw(performance.now())
    })
    ro.observe(canvas)
    const io = new IntersectionObserver(([entry]) => {
      visible = !!entry?.isIntersecting
      cancelAnimationFrame(raf)
      if (visible && !reduced) raf = requestAnimationFrame(draw)
    })
    io.observe(canvas)
    const unsubscribe = reduced ? progress.on('change', () => draw(0)) : () => {}
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      io.disconnect()
      unsubscribe()
    }
  }, [progress, reduced])
  return (
    <>
      <canvas
        ref={ref}
        className="absolute inset-0 size-full"
        role="img"
        aria-label="A standing human figure made of points is scanned, then dissolves and regroups into a network linking symptoms to safety checks and the five triage levels"
      />
      <motion.ul aria-hidden style={{ opacity: labelOpacity }} className="pointer-events-none absolute inset-0">
        {nodes.map((n) => (
          <li
            key={n.id}
            className="absolute -translate-y-1/2 whitespace-nowrap text-[11px] font-medium md:text-sm"
            style={{
              left: n.x,
              top: n.y,
              transform: `translate(${n.level ? '18px' : n.side === 'left' ? 'calc(-100% - 18px)' : '-50%'}, ${n.side === 'centre' ? '22px' : '-50%'})`,
              color: n.level ? LEVEL_HEX[n.level] : 'var(--color-text)',
            }}
          >
            {n.label}
          </li>
        ))}
      </motion.ul>
    </>
  )
}

interface Dot {
  lane: number
  x: number
  y: number
  jitter: number
}

/** Patients stream from a crowd through the Nexus desk into five lanes moving at their level's pace. */
export function QueueLanes() {
  const ref = useRef<HTMLCanvasElement>(null)
  const reduced = useMotionLevel('story') === 'reduced'
  useEffect(() => {
    const canvas = ref.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    let dots: Dot[] = []
    let w = 0
    let h = 0
    let raf = 0
    let last = 0
    let visible = false
    let spawn = 0
    const laneY = (i: number) => h * (0.16 + i * 0.17)
    const desk = () => w * 0.22
    const end = () => w * 0.9
    if (reduced) {
      for (let i = 0; i < 90; i++) dots.push({ lane: pickLane(Math.random()), x: Math.random(), y: Math.random(), jitter: Math.random() })
    }
    const draw = (t: number) => {
      const dt = Math.min(48, t - last || 16) / 1000
      last = t
      ctx.clearRect(0, 0, w, h)
      ctx.font = '13px Geist Variable, system-ui, sans-serif'
      QUEUE_LANES.forEach((lane, i) => {
        const y = laneY(i)
        ctx.globalAlpha = 0.18
        ctx.strokeStyle = lane.color
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(desk(), y)
        ctx.lineTo(end(), y)
        ctx.stroke()
        ctx.globalAlpha = 0.9
        ctx.fillStyle = lane.color
        ctx.fillText(lane.label, end() + 12, y + 4)
      })
      ctx.globalAlpha = 0.5
      ctx.fillStyle = INK.muted
      ctx.fillText('Arrivals', 0, h * 0.06)
      ctx.fillText('Doctors', end() - 50, h * 0.06)
      if (!reduced) {
        spawn += dt
        while (spawn > 0.09) {
          spawn -= 0.09
          dots.push({ lane: pickLane(Math.random()), x: 0, y: Math.random(), jitter: Math.random() })
        }
      }
      dots = dots.filter((d) => d.x < 1)
      for (const d of dots) {
        const lane = QUEUE_LANES[d.lane]!
        if (!reduced) d.x += dt * (d.x < 0.3 ? 0.35 : lane.speed)
        let x: number
        let y: number
        if (d.x < 0.3) {
          const k = d.x / 0.3
          x = k * desk()
          const from = h * (0.15 + d.y * 0.7)
          y = from + (laneY(d.lane) - from) * k * k
        } else {
          const k = (d.x - 0.3) / 0.7
          x = desk() + (end() - desk()) * k
          y = laneY(d.lane) + (d.jitter - 0.5) * 10
        }
        ctx.globalAlpha = d.x < 0.3 ? 0.55 : 0.95
        ctx.fillStyle = d.x < 0.3 ? INK.text : lane.color
        ctx.beginPath()
        ctx.arc(x, y, d.lane < 2 ? 4 : 3, 0, 7)
        ctx.fill()
      }
      ctx.globalAlpha = 1
      ctx.strokeStyle = INK.accent
      ctx.beginPath()
      ctx.moveTo(desk(), h * 0.08)
      ctx.lineTo(desk(), h * 0.92)
      ctx.stroke()
      ctx.fillStyle = INK.accent
      ctx.fillText('Nexus at the desk', desk() + 8, h * 0.06)
      if (visible && !reduced) raf = requestAnimationFrame(draw)
    }
    const ro = new ResizeObserver(() => {
      ;({ w, h } = fit(canvas, ctx))
      draw(performance.now())
    })
    ro.observe(canvas)
    const io = new IntersectionObserver(([entry]) => {
      visible = !!entry?.isIntersecting
      cancelAnimationFrame(raf)
      if (visible && !reduced) {
        last = 0
        raf = requestAnimationFrame(draw)
      }
    })
    io.observe(canvas)
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      io.disconnect()
    }
  }, [reduced])
  return (
    <canvas
      ref={ref}
      className="h-[420px] w-full md:h-[480px]"
      role="img"
      aria-label="Patients flow from a crowd on the left through the Nexus desk into five priority lanes; red and orange emergencies travel fastest to the doctors"
    />
  )
}
