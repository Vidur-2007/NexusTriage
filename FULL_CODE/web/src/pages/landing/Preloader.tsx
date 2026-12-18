import { motion } from 'motion/react'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { INK, preloaderPoints, smoothstep } from './geometry'
import { markIntroSeen } from './intro'

const POINTS = 2400
const COUNT_MS = 1700
const MORPH: [number, number] = [1400, 2400]
const BEAT_MS = 2450
const REVEAL_MS = 2900
const END_MS = 3800

interface Props {
  onReveal: () => void
  onDone: () => void
}

/** First-visit intro: a point sphere becomes a beating heart while a counter reaches 100, then the panel slides up. */
export function Preloader({ onReveal, onDone }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [pct, setPct] = useState(0)
  const [revealed, setRevealed] = useState(false)
  const revealedRef = useRef(false)
  const doneRef = useRef(false)

  const reveal = () => {
    if (revealedRef.current) return
    revealedRef.current = true
    markIntroSeen()
    setRevealed(true)
    onReveal()
  }
  const autoReveal = useEffectEvent(reveal)

  useEffect(() => {
    const canvas = canvasRef.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    const { sphere, heart } = preloaderPoints(POINTS)
    let w = 0
    let h = 0
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      w = canvas.clientWidth
      h = canvas.clientHeight
      canvas.width = w * dpr
      canvas.height = h * dpr
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }
    resize()
    const ro = new ResizeObserver(resize)
    ro.observe(canvas)
    const start = performance.now()
    let raf = 0
    let fired = false
    const frame = (now: number) => {
      const n = now - start
      const morph = smoothstep(MORPH[0], MORPH[1], n)
      const pulse = Math.exp(-(((n - BEAT_MS) / 90) ** 2))
      const fade = smoothstep(2700, 3600, n)
      setPct(Math.round(100 * smoothstep(0, COUNT_MS, n)))
      ctx.clearRect(0, 0, w, h)
      const rot = n * 6e-4 * (1 - morph * 0.7)
      const cos = Math.cos(rot)
      const sin = Math.sin(rot)
      const scale = (Math.min(w, h) / 40) * (1 + 0.06 * pulse)
      for (let i = 0; i < POINTS; i++) {
        const a = sphere[i]!
        const b = heart[i]!
        const x = a[0] + (b[0] - a[0]) * morph
        const y = a[1] + (b[1] - a[1]) * morph
        const z = a[2] + (b[2] - a[2]) * morph
        const px = x * cos + z * sin
        const depth = -x * sin + z * cos - fade * 60
        if (depth < -38) continue
        const persp = 40 / (40 + depth)
        ctx.globalAlpha = Math.max(0.15, Math.min(1, 0.8 - depth * 0.03)) * (1 - fade * 0.6)
        ctx.fillStyle = pulse > 0.3 && i % 3 === 0 ? INK.lime : INK.accent
        const size = Math.min(6, 1.4 * persp)
        ctx.fillRect(w / 2 + px * scale * persp, h / 2 + y * scale * persp, size, size)
      }
      ctx.globalAlpha = 1
      if (n > REVEAL_MS && !fired) {
        fired = true
        autoReveal()
      }
      if (n < END_MS) raf = requestAnimationFrame(frame)
    }
    raf = requestAnimationFrame(frame)
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
    }
  }, [])

  return (
    <motion.div
      role="status"
      aria-label={`Loading Nexus Triage, ${pct}%`}
      initial={{ y: '0%' }}
      animate={{ y: revealed ? '-100%' : '0%' }}
      transition={{ type: 'spring', stiffness: 170, damping: 26 }}
      onAnimationComplete={() => {
        if (revealedRef.current && !doneRef.current) {
          doneRef.current = true
          onDone()
        }
      }}
      className="scope-dark fixed inset-0 z-[100] overflow-hidden bg-bg text-text"
    >
      <canvas ref={canvasRef} aria-hidden className="absolute inset-0 size-full" />
      <div className="relative flex h-full flex-col justify-between p-6 md:p-10">
        <div className="flex items-start justify-between gap-4 text-sm text-muted">
          <p>
            Nexus preloader · seq 048
            <br />
            OPD triage, est. 2026
          </p>
          <button
            type="button"
            onClick={reveal}
            className="min-h-11 px-3 text-sm text-muted underline-offset-4 hover:text-text hover:underline"
          >
            Skip intro
          </button>
        </div>
        <div className="flex items-end justify-between gap-6">
          <p className="tabular text-[18vw] font-light leading-[0.8] md:text-[11rem]">
            {String(pct).padStart(3, '0')}
            <span className="text-[0.3em] text-muted">%</span>
          </p>
          <p className="max-w-[22ch] pb-2 text-right text-sm text-muted">800 patients. Two doctors. Loading the triage desk.</p>
        </div>
      </div>
    </motion.div>
  )
}
