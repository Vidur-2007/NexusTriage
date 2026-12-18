import { ArrowDown, ArrowRight, ArrowUpRight, Check, MousePointer2 } from 'lucide-react'
import {
  AnimatePresence,
  motion,
  useInView,
  useMotionValue,
  useMotionValueEvent,
  useScroll,
  useSpring,
  useTransform,
} from 'motion/react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { useMetrics } from '@/api/hooks'
import { easeOutExpo, springs } from '@/design/motion'
import { cn } from '@/lib/cn'
import { useMotionLevel } from '@/lib/useMotionLevel'
import { HeartCanvas, HumanNetwork, PulseLine, QueueLanes } from './canvases'
import { LARGEST_LEVEL, LEVEL_ROWS, TRAINING_VISITS } from './geometry'
import { Rise } from './Rise'

const H2 = 'mt-3 font-serif text-[2.75rem] font-normal leading-[1.02] md:text-[4.5rem]'

function scrollToId(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })
}

interface ButtonProps {
  to?: string
  onClick?: () => void
  variant?: 'primary' | 'ghost'
  children: ReactNode
  className?: string
}

/** Story CTA that leans towards the pointer and presses to 0.97. */
export function StoryButton({ to, onClick, variant = 'primary', children, className }: ButtonProps) {
  const reduced = useMotionLevel('story') === 'reduced'
  const x = useMotionValue(0)
  const y = useMotionValue(0)
  const sx = useSpring(x, springs.story)
  const sy = useSpring(y, springs.story)
  const cls = cn(
    'relative inline-flex h-12 items-center gap-2 rounded-[10px] px-6 font-medium',
    variant === 'primary' ? 'bg-accent text-bg' : 'glass text-text',
    className,
  )
  const move = (e: React.PointerEvent<HTMLElement>) => {
    if (reduced || e.pointerType !== 'mouse') return
    const r = e.currentTarget.getBoundingClientRect()
    x.set((e.clientX - r.left - r.width / 2) * 0.3)
    y.set((e.clientY - r.top - r.height / 2) * 0.4)
  }
  const leave = () => {
    x.set(0)
    y.set(0)
  }
  const inner = (
    <motion.span style={{ x: sx, y: sy }} className="inline-flex items-center gap-2">
      {children}
    </motion.span>
  )
  return to ? (
    <motion.span whileTap={{ scale: 0.97 }} className="inline-block" onPointerMove={move} onPointerLeave={leave}>
      <Link to={to} className={cls}>
        {inner}
      </Link>
    </motion.span>
  ) : (
    <motion.button type="button" whileTap={{ scale: 0.97 }} onClick={onClick} onPointerMove={move} onPointerLeave={leave} className={cls}>
      {inner}
    </motion.button>
  )
}

export function ScrollProgress() {
  const { scrollYProgress } = useScroll()
  const scaleX = useSpring(scrollYProgress, { stiffness: 200, damping: 40 })
  return <motion.div aria-hidden style={{ scaleX }} className="fixed inset-x-0 top-0 z-50 h-0.5 origin-left bg-accent" />
}

const NAV: [string, string][] = [
  ['human', 'The human'],
  ['decision', 'Decision'],
  ['oversight', 'Oversight'],
  ['operations', 'Operations'],
]

export function TopNav() {
  const { scrollY } = useScroll()
  const backdrop = useSpring(0, { stiffness: 200, damping: 40 })
  useMotionValueEvent(scrollY, 'change', (v) => backdrop.set(v > 40 ? 1 : 0))
  return (
    <nav aria-label="Top" className="fixed inset-x-0 top-0 z-40">
      <motion.div aria-hidden style={{ opacity: backdrop }} className="absolute inset-0 border-b hairline bg-bg/85 backdrop-blur-md" />
      <div className="relative mx-auto flex max-w-[1440px] items-center gap-6 px-6 py-4 lg:px-16">
        <Link to="/" className="text-[15px] font-semibold tracking-[0.16em]">
          NEXUS
        </Link>
        <ul className="ml-auto hidden items-center gap-1 md:flex">
          {NAV.map(([id, label]) => (
            <li key={id}>
              <button type="button" onClick={() => scrollToId(id)} className="min-h-11 px-3 text-sm text-muted transition-colors hover:text-text">
                {label}
              </button>
            </li>
          ))}
        </ul>
        <Link
          to="/console"
          className="inline-flex min-h-11 items-center gap-2 rounded-[10px] bg-accent px-4 text-sm font-medium text-bg transition-colors hover:bg-lime max-md:ml-auto"
        >
          Launch console <span aria-hidden>↗</span>
        </Link>
      </div>
    </nav>
  )
}

const CARD = 'rounded-xl border hairline bg-surface/85 px-4 py-3 text-[13px] text-muted backdrop-blur-sm'
const VALUE = 'tabular block text-2xl font-normal text-text'

function FloatCard({ className, delay, children }: { className: string; delay: number; children: ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay, duration: 0.9, ease: easeOutExpo }}
      className={`${CARD} ${className}`}
    >
      {children}
    </motion.div>
  )
}

export function Hero() {
  const recall = useMetrics().data?.score?.emergency_recall
  return (
    <section aria-label="Introduction" className="relative overflow-hidden">
      <div className="mx-auto grid min-h-dvh max-w-[1440px] items-center gap-10 px-6 pb-20 pt-28 lg:grid-cols-[1fr_1.1fr] lg:px-16">
        <div>
          <Rise as="h1" className="max-w-[12ch] font-display text-display-md font-normal sm:text-display-lg xl:text-display-xl">
            800 patients. Two doctors. Every second matters.
          </Rise>
          <motion.p
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.7, duration: 0.8, ease: easeOutExpo }}
            className="mt-6 max-w-[46ch] text-lg text-muted"
          >
            An OPD triage platform that helps nurses spot the patient who can’t wait, route everyone else to the right department and keep the
            queue moving, even without internet.
          </motion.p>
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.9, duration: 0.8, ease: easeOutExpo }}
            className="mt-10 flex flex-wrap gap-3"
          >
            <StoryButton onClick={() => scrollToId('human')}>
              Explore the platform <ArrowDown aria-hidden className="size-4" />
            </StoryButton>
            <StoryButton variant="ghost" to="/console">
              Launch the console <ArrowUpRight aria-hidden className="size-4" />
            </StoryButton>
          </motion.div>
        </div>
        <div className="relative h-[min(640px,78dvh)] min-h-[420px] max-sm:grid max-sm:h-auto max-sm:min-h-0 max-sm:gap-2">
          <HeartCanvas className="absolute inset-0 size-full max-sm:relative max-sm:h-[340px]" />
          <FloatCard delay={0.5} className="absolute left-0 top-[8%] w-44 max-sm:static max-sm:w-auto">
            Patients today
            <b className={VALUE}>186</b>
            OPD desk 2 · demo
          </FloatCard>
          <FloatCard delay={0.7} className="absolute right-0 top-[3%] w-56 max-sm:static max-sm:w-auto">
            Token 48 · Woman, 34
            <b className="block text-xl font-medium leading-tight text-l1">Level 1 · Emergency</b>
            SpO2 88% fired B.SPO2_LT_92
          </FloatCard>
          <FloatCard delay={0.9} className="absolute bottom-[10%] left-[2%] w-60 max-sm:static max-sm:w-auto">
            Live pulse · Token 48
            <b className={VALUE}>104 bpm</b>
            <PulseLine className="mt-1 block h-11 w-full" />
          </FloatCard>
          <FloatCard delay={1.1} className="absolute bottom-[14%] right-[2%] w-48 max-sm:static max-sm:w-auto">
            Emergency recall
            <b className={VALUE}>{recall == null ? '95.8%' : `${(recall * 100).toFixed(1)}%`}</b>
            official holdout
          </FloatCard>
        </div>
      </div>
    </section>
  )
}

const VITALS = [
  { k: 'BP', v: '118/76', pos: 'left-[54%] top-[22%]' },
  { k: 'Pulse', v: '104 bpm', pos: 'left-[70%] top-[36%]' },
  { k: 'Temp', v: '37.6 °C', pos: 'left-[50%] top-[58%]' },
  { k: 'SpO2', v: '88%', pos: 'left-[72%] top-[64%]', alert: true },
]

export function Human() {
  const ref = useRef<HTMLElement>(null)
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end end'] })
  const firstOpacity = useTransform(scrollYProgress, [0, 0.36, 0.46], [1, 1, 0])
  const secondOpacity = useTransform(scrollYProgress, [0.6, 0.74], [0, 1])
  const secondY = useTransform(scrollYProgress, [0.6, 0.74], [24, 0])
  return (
    <section ref={ref} id="human" aria-label="The human and the intelligence" className="relative h-[340vh]">
      <div className="sticky top-0 h-dvh overflow-hidden">
        <HumanNetwork progress={scrollYProgress} />
        <motion.div style={{ opacity: firstOpacity }} className="pointer-events-none absolute inset-0 hidden lg:block">
          {VITALS.map((v) => (
            <div key={v.k} className={`absolute ${v.pos} rounded-lg border hairline bg-surface/80 px-3 py-2 text-xs text-muted backdrop-blur-sm`}>
              {v.k}
              <b className={`tabular block text-lg font-normal ${v.alert ? 'text-l1' : 'text-text'}`}>{v.v}</b>
            </div>
          ))}
        </motion.div>
        <div className="relative mx-auto flex h-full max-w-[1440px] items-end px-6 pb-16 lg:items-center lg:px-16 lg:pb-0">
          <motion.div style={{ opacity: firstOpacity }} className="absolute max-w-md max-lg:bottom-16">
            <p className="text-sm text-accent">The human</p>
            <Rise className={H2}>Every token is a person.</Rise>
            <p className="mt-5 text-lg text-muted">
              A woman, 34, says “khansi 3 din se, halka bukhar”. Her cough sounds routine. Her oxygen is 88%. At the desk the nurse has about 30
              seconds to notice.
            </p>
          </motion.div>
          <motion.div style={{ opacity: secondOpacity, y: secondY }} className="absolute max-w-sm max-lg:bottom-16">
            <p className="text-sm text-accent">The intelligence</p>
            <Rise className={H2}>Her words and vitals become a decision path.</Rise>
            <p className="mt-5 text-lg text-muted">
              Vitals are checked for typos, the complaint is read in Hinglish, 31 safety rules set a floor, and calibrated models pick the safest
              level at or above it.
            </p>
          </motion.div>
        </div>
      </div>
    </section>
  )
}

export function Decision() {
  return (
    <section id="decision" aria-labelledby="decision-h" className="px-6 py-28 lg:px-16 lg:py-40">
      <div className="mx-auto max-w-[1440px]">
        <p className="text-sm text-accent">The decision</p>
        <Rise id="decision-h" className={`${H2} max-w-[18ch]`}>One of five levels. Never a level below what the rules allow.</Rise>
        <ol className="mt-16 border-t hairline">
          {LEVEL_ROWS.map((row, i) => {
            const colour = `var(--color-l${row.n})`
            return (
              <motion.li
                key={row.n}
                initial={{ opacity: 0, x: -40 }}
                whileInView={{ opacity: 1, x: 0 }}
                viewport={{ once: true, margin: '-12%' }}
                transition={{ delay: i * 0.08, duration: 1, ease: easeOutExpo }}
                className="group relative grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-6 border-b hairline py-5 md:grid-cols-[8rem_minmax(0,1.2fr)_minmax(0,1fr)_7rem] md:gap-x-10"
              >
                <span className="font-serif text-[6rem] leading-[0.85] md:text-[10rem]" style={{ color: colour }}>
                  {row.n}
                </span>
                <div>
                  <p className="font-serif text-3xl md:text-5xl">{row.name}</p>
                  <p className="mt-1 text-muted">Seen {row.target}</p>
                </div>
                <p className="col-span-2 mt-3 text-muted md:col-span-1 md:mt-0">{row.example}</p>
                <div className="col-span-2 mt-3 md:col-span-1 md:mt-0 md:text-right">
                  <span className="tabular text-2xl">{((row.count / TRAINING_VISITS) * 100).toFixed(1)}%</span>
                  <span className="mt-2 block h-1 overflow-hidden rounded-full bg-track">
                    <motion.span
                      className="block h-full rounded-full"
                      style={{ backgroundColor: colour }}
                      initial={{ width: 0 }}
                      whileInView={{ width: `${Math.max(2, (row.count / LARGEST_LEVEL) * 100)}%` }}
                      viewport={{ once: true }}
                      transition={{ delay: 0.3 + i * 0.08, duration: 1.2, ease: easeOutExpo }}
                    />
                  </span>
                </div>
              </motion.li>
            )
          })}
        </ol>
        <p className="mt-6 text-sm text-muted">
          Share of each level across the 21,455 training visits in the organizers’ data. Bars are scaled to the largest level.
        </p>
      </div>
    </section>
  )
}

const STEPS = 4

export function Oversight() {
  const cardRef = useRef<HTMLDivElement>(null)
  const inView = useInView(cardRef, { margin: '-20%' })
  const reduced = useMotionLevel('story') === 'reduced'
  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!inView || reduced) return
    const id = setInterval(() => setTick((s) => (s + 1) % STEPS), 1900)
    return () => clearInterval(id)
  }, [inView, reduced])
  const step = reduced ? 3 : tick
  const accepted = step >= 2
  return (
    <section id="oversight" aria-labelledby="oversight-h" className="bg-surface px-6 py-28 lg:px-16 lg:py-40">
      <div className="mx-auto grid max-w-[1440px] items-center gap-16 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div>
          <p className="text-sm text-accent">Human oversight</p>
          <Rise id="oversight-h" className={H2}>Nexus recommends. The nurse decides.</Rise>
          <ul className="mt-8 grid gap-4 text-lg text-muted">
            <li>
              <span className="text-text">Anyone can raise a level.</span> Escalating never needs permission.
            </li>
            <li>
              <span className="text-text">Lowering one needs a doctor and a reason,</span> written into the record.
            </li>
            <li>
              <span className="text-text">When the data can’t be trusted,</span> Nexus asks the nurse to check now instead of guessing.
            </li>
            <li>
              <span className="text-text">Every action is hash-chained,</span> so an edited record breaks the chain.
            </li>
          </ul>
        </div>
        <div ref={cardRef} className="relative mx-auto w-full max-w-xl">
          <div className="rounded-2xl border hairline bg-bg p-6 md:p-8">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-sm text-muted">Token 47 · Man, 58 · walk-in</p>
                <p className="mt-2 text-lg">“seene mein dard, saans phool rahi hai, pasina aa raha”</p>
              </div>
              <p className="tabular shrink-0 text-sm text-muted">10:39</p>
            </div>
            <div className="mt-6 grid grid-cols-4 gap-px overflow-hidden rounded-lg bg-[var(--color-hairline)] text-sm">
              {[
                ['BP', '150/96'],
                ['Pulse', '112'],
                ['Temp', '36.9'],
                ['SpO2', '95%'],
              ].map(([k, v]) => (
                <div key={k} className="bg-raised px-3 py-2.5 text-muted">
                  {k}
                  <b className="tabular block text-base font-normal text-text">{v}</b>
                </div>
              ))}
            </div>
            <div className="mt-6 flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="text-sm text-muted">Nexus recommends · for nurse review</p>
                <p className="mt-1 text-4xl font-light text-l2">Level 2 · Emergency</p>
                <p className="mt-2 text-sm text-muted">RF_CHEST_PAIN_CARDIAC · model estimate 81–92% · Emergency/Casualty</p>
              </div>
            </div>
            <div className="relative mt-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {['Accept', 'Escalate', 'Remeasure', 'Override'].map((label, i) => (
                <motion.span
                  key={label}
                  animate={i === 0 && step === 1 ? { scale: 0.96 } : { scale: 1 }}
                  className={`flex min-h-11 items-center justify-center gap-1.5 rounded-lg border text-sm ${
                    i === 0 ? (accepted ? 'border-accent bg-accent text-bg' : 'border-accent text-accent') : 'hairline text-muted'
                  }`}
                >
                  {i === 0 && accepted && <Check aria-hidden className="size-4" />}
                  {i === 0 && accepted ? 'Accepted' : label}
                </motion.span>
              ))}
              {!reduced && (
                <motion.span
                  aria-hidden
                  className="pointer-events-none absolute left-0 top-0 text-text"
                  animate={
                    step === 0 ? { x: 260, y: 80, opacity: 0 } : step === 1 ? { x: 60, y: 16, opacity: 1 } : { x: 64, y: 20, opacity: step === 3 ? 0 : 1 }
                  }
                  transition={{ duration: 0.9, ease: easeOutExpo }}
                >
                  <MousePointer2 className="size-5 fill-text" />
                </motion.span>
              )}
            </div>
            <div className="mt-5 min-h-12 border-t hairline pt-4 text-sm" aria-live="polite">
              <AnimatePresence mode="wait">
                {accepted ? (
                  <motion.p
                    key="ok"
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.5, ease: easeOutExpo }}
                  >
                    <span className="text-accent">Accepted by R. Lakshmi, 10:40.</span>{' '}
                    <span className="tabular text-muted">Audit #19 · prev 6fc1b5a5… → 9e2d71c0…</span>
                  </motion.p>
                ) : (
                  <motion.p key="wait" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="text-muted">
                    Waiting for the nurse. The doctor is alerted if nobody reviews it in 2 minutes.
                  </motion.p>
                )}
              </AnimatePresence>
            </div>
          </div>
          <p className="mt-3 text-xs text-muted">Sample patient, shown for illustration.</p>
        </div>
      </div>
    </section>
  )
}

const OPS_FIGURES: [string, string][] = [
  ['21.2 → 0.3 min', 'median wait for an emergency, first come first served against Nexus'],
  ['under 1 min', 'longer at the median for routine Level 5 patients'],
  ['2 doctors', 'unchanged: Nexus reorders the queue, it doesn’t add staff'],
]

export function Operations() {
  return (
    <section id="operations" aria-labelledby="operations-h" className="px-6 py-28 lg:px-16 lg:py-40">
      <div className="mx-auto max-w-[1440px]">
        <p className="text-sm text-accent">Hospital operations</p>
        <Rise id="operations-h" className={`${H2} max-w-[20ch]`}>The queue sorts itself. Nobody waits longer than they should.</Rise>
        <div className="mt-14 rounded-2xl border hairline bg-surface p-4 md:p-8">
          <QueueLanes />
        </div>
        <dl className="mt-10 grid gap-8 border-t hairline pt-8 sm:grid-cols-3">
          {OPS_FIGURES.map(([value, label]) => (
            <div key={value} className="flex flex-col-reverse justify-end">
              <dt className="mt-2 max-w-[30ch] text-muted">{label}</dt>
              <dd className="tabular text-4xl font-light">{value}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-6 text-sm text-muted">
          Figures from the queue simulation on the organizers’ arrival log, not measured in a hospital. The animation is illustrative.
        </p>
        <div className="mt-14">
          <StoryButton to="/queue">
            Open the live queue <ArrowRight aria-hidden className="size-4" />
          </StoryButton>
        </div>
      </div>
    </section>
  )
}
