import { ArrowDown, ArrowRight } from 'lucide-react'
import { motion, useMotionValueEvent, useScroll, useTransform } from 'motion/react'
import { lazy, Suspense, useRef, useState } from 'react'
import { MagneticButton } from '@/components/MagneticButton'
import { SplitWords } from '@/components/SplitWords'
import { easeOutExpo } from '@/design/motion'
import { LANE_HEX, LANE_LABELS, LANE_SHARES } from '@/three/mix'
import { detectGpuTier } from '@/three/useGpuTier'

const HeroScene = lazy(() => import('@/three/HeroScene'))

function Poster() {
  return (
    <div aria-hidden className="absolute inset-0 overflow-hidden">
      <img src="/hero-poster.jpg" alt="" className="size-full object-cover opacity-90" onError={(e) => (e.currentTarget.style.display = 'none')} />
      <div className="absolute inset-0 bg-[radial-gradient(40%_35%_at_50%_50%,color-mix(in_oklab,var(--color-accent)_22%,transparent),transparent_70%),radial-gradient(60%_50%_at_70%_60%,color-mix(in_oklab,var(--color-violet)_18%,transparent),transparent)]" />
    </div>
  )
}

/** Section 1: the stream sorts itself as you scroll through the pinned hero. */
export function Hero() {
  const section = useRef<HTMLElement>(null)
  const scroll = useRef(0)
  const [tier] = useState(detectGpuTier)
  const [fps, setFps] = useState<number>()
  const { scrollYProgress } = useScroll({ target: section, offset: ['start start', 'end end'] })
  useMotionValueEvent(scrollYProgress, 'change', (v) => (scroll.current = v))
  const copyOpacity = useTransform(scrollYProgress, [0, 0.45], [1, 0])
  const copyY = useTransform(scrollYProgress, [0, 0.45], [0, -60])
  const legendOpacity = useTransform(scrollYProgress, [0.25, 0.6], [0, 1])
  const debug = new URLSearchParams(window.location.search).has('fps')

  return (
    <section ref={section} aria-label="Introduction" className="relative h-[200vh]">
      <div className="sticky top-0 h-dvh overflow-hidden">
        {tier === 'low' ? <Poster /> : (
          <Suspense fallback={<Poster />}>
            <HeroScene tier={tier} scroll={scroll} onFps={debug ? setFps : undefined} />
          </Suspense>
        )}
        <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-40 bg-gradient-to-t from-bg to-transparent" />
        {/* Scrim so the copy stays readable over the particles (AA contrast) */}
        <motion.div aria-hidden style={{ opacity: copyOpacity }} className="pointer-events-none absolute inset-0 bg-[radial-gradient(55%_60%_at_50%_50%,rgb(6_7_10/0.75),transparent)] lg:bg-[radial-gradient(45%_70%_at_22%_50%,rgb(6_7_10/0.8),transparent)]" />
        <motion.div style={{ opacity: copyOpacity, y: copyY }} className="relative z-10 mx-auto flex h-full max-w-[1440px] flex-col items-center justify-center px-6 text-center lg:items-start lg:px-16 lg:text-left">
          <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.2, duration: 0.8 }} className="glass mb-6 rounded-full px-4 py-1.5 text-xs tracking-wide text-muted">
            Zenith '26 · HC-01 OPD triage assistant
          </motion.p>
          <SplitWords as="h1" text="800 patients. 2 doctors. Who goes first?" className="max-w-3xl font-display text-display-md font-semibold sm:text-display-lg lg:text-display-xl" />
          <motion.p initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.7, duration: 0.8, ease: easeOutExpo }} className="mt-6 max-w-xl text-balance text-lg text-muted">
            Nexus Triage reads one intake form, in any of the languages patients actually write, and suggests a level in under a second, with the rules a nurse can check on top.
          </motion.p>
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.9, duration: 0.8, ease: easeOutExpo }} className="mt-10 flex flex-wrap justify-center gap-3 lg:justify-start">
            <MagneticButton to="/console">Open the nurse console <ArrowRight aria-hidden className="size-4" /></MagneticButton>
            <MagneticButton variant="ghost" onClick={() => document.getElementById('how')?.scrollIntoView({ behavior: 'smooth' })}>
              Watch the 60-second demo <ArrowDown aria-hidden className="size-4" />
            </MagneticButton>
          </motion.div>
        </motion.div>
        <motion.ul style={{ opacity: legendOpacity }} aria-label="Lane mix" className="absolute inset-x-0 bottom-10 z-10 mx-auto flex max-w-3xl flex-wrap justify-center gap-x-5 gap-y-2 px-6 text-xs text-muted">
          {LANE_LABELS.map((l, i) => (
            <li key={l} className="flex items-center gap-1.5">
              <span className="size-2 rounded-full" style={{ backgroundColor: LANE_HEX[i], boxShadow: `0 0 10px ${LANE_HEX[i]}` }} />
              {l} <span className="tabular">{(LANE_SHARES[i]! * 100).toFixed(1)}%</span>
            </li>
          ))}
        </motion.ul>
        {fps != null && <p className="tabular absolute right-3 top-3 z-20 rounded bg-black/60 px-2 py-1 text-xs" data-testid="fps">{fps.toFixed(0)} fps · {tier}</p>}
      </div>
    </section>
  )
}
