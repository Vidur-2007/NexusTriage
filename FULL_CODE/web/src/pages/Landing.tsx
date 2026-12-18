import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import { Disclaimer } from '@/components/Disclaimer'
import { useMotionLevel } from '@/lib/useMotionLevel'
import { introSeen } from './landing/intro'
import { Preloader } from './landing/Preloader'
import { Decision, Hero, Human, Operations, Oversight, ScrollProgress, StoryButton, TopNav } from './landing/sections'

type Phase = 'intro' | 'revealing' | 'page'

function LandingPage() {
  return (
    <main className="scope-dark min-h-dvh overflow-x-clip bg-bg text-text">
      <ScrollProgress />
      <TopNav />
      <Hero />
      <Human />
      <Decision />
      <Oversight />
      <Operations />
      <footer className="border-t hairline px-6 py-24 text-center">
        <p className="font-serif text-[3rem] leading-none md:text-[5.5rem]">Ready when the queue is.</p>
        <div className="mt-8">
          <StoryButton to="/console">
            Open the console <ArrowRight aria-hidden className="size-4" />
          </StoryButton>
        </div>
        <Disclaimer className="mx-auto mt-16 max-w-xl justify-center text-left" />
      </footer>
    </main>
  )
}

/** Story landing (route `/`): first-visit intro, then the scroll story. */
export function Component() {
  const reduced = useMotionLevel('story') === 'reduced'
  const [phase, setPhase] = useState<Phase>(() => (reduced || introSeen() ? 'page' : 'intro'))
  return (
    <>
      {phase !== 'page' && <Preloader onReveal={() => setPhase('revealing')} onDone={() => setPhase('page')} />}
      {phase !== 'intro' && <LandingPage />}
    </>
  )
}
