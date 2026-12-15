import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router'
import { Disclaimer } from '@/components/Disclaimer'

export function Component() {
  return (
    <main className="relative grid min-h-dvh place-items-center overflow-hidden px-6">
      <div aria-hidden className="absolute inset-0 bg-[radial-gradient(60%_50%_at_50%_40%,color-mix(in_oklab,var(--color-violet)_25%,transparent),transparent)]" />
      <div className="relative max-w-3xl text-center">
        <h1 className="font-display text-display-md font-semibold md:text-display-xl">800 patients. 2 doctors. Who goes first?</h1>
        <p className="mx-auto mt-6 max-w-xl text-muted">Nexus Triage reads one intake form and suggests a level in under a second, with rules a nurse can check.</p>
        <Link to="/console" className="mt-10 inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 font-medium text-bg active:scale-[0.97]">
          Open the nurse console <ArrowRight className="size-4" />
        </Link>
        <Disclaimer className="mx-auto mt-16 max-w-md justify-center" />
      </div>
    </main>
  )
}
