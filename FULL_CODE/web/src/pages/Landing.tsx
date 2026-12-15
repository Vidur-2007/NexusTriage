import { ArrowRight } from 'lucide-react'
import { motion, useScroll, useSpring } from 'motion/react'
import { Disclaimer } from '@/components/Disclaimer'
import { MagneticButton } from '@/components/MagneticButton'
import { Explain } from './landing/Explain'
import { Hero } from './landing/Hero'
import { Pipeline } from './landing/Pipeline'
import { Problem } from './landing/Problem'
import { QueueImpact } from './landing/QueueImpact'
import { Responsibility } from './landing/Responsibility'
import { SafetyFirst } from './landing/SafetyFirst'

function ScrollProgress() {
  const { scrollYProgress } = useScroll()
  const scaleX = useSpring(scrollYProgress, { stiffness: 200, damping: 40 })
  return <motion.div aria-hidden style={{ scaleX }} className="fixed inset-x-0 top-0 z-50 h-0.5 origin-left bg-gradient-to-r from-accent to-violet" />
}

export function Component() {
  return (
    <main className="overflow-x-clip">
      <ScrollProgress />
      <nav aria-label="Top" className="fixed inset-x-0 top-0 z-40 flex items-center justify-between px-6 py-4">
        <span className="font-display text-xl font-semibold tracking-tight">Nexus<span className="text-accent">.</span></span>
        <a href="/console" className="glass rounded-full px-4 py-2 text-sm hover:text-accent">Console</a>
      </nav>
      <Hero />
      <Problem />
      <Pipeline />
      <SafetyFirst />
      <Explain />
      <QueueImpact />
      <Responsibility />
      <footer className="border-t hairline px-6 py-24 text-center">
        <p className="font-display text-display-md font-semibold">Ready when the queue is.</p>
        <div className="mt-8"><MagneticButton to="/console">Open the nurse console <ArrowRight aria-hidden className="size-4" /></MagneticButton></div>
        <Disclaimer className="mx-auto mt-16 max-w-xl justify-center text-left" />
      </footer>
    </main>
  )
}
