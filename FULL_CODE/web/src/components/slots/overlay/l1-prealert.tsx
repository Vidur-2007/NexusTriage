/**
 * F40 overlay: one banner per ambulance on the way, "Ambulance in 8 min: 45 M, road accident", counting
 * down to the ETA, with "Start triage" (marks it arrived, audited, and opens the console with it loaded).
 * Hidden on the pre-alert page itself, which lists the same. Owner: L1 (01-LAPTOP-1-SPEC.md F40).
 */
import { Ambulance } from 'lucide-react'
import { useLocation } from 'react-router'
import { etaText, prealertLine, useNow, usePrealerts, useStartTriage, type Prealert } from '@/api/features/l1-prealert'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

export const order = 15

function Banner({ p, now }: { p: Prealert; now: number }) {
  const t = useT()
  const { start, pending } = useStartTriage()
  const eta = etaText(p.eta_at, now)
  const line = prealertLine(p)
  return (
    <div role="status" data-prealert={p.id} className={cn('pointer-events-auto flex items-center gap-3 rounded-xl border-2 bg-bg/95 px-4 py-2 shadow-lg backdrop-blur', eta.due ? 'border-l1' : 'border-l2')}>
      <Ambulance aria-hidden className={cn('size-5 shrink-0', eta.due ? 'text-l1' : 'text-l2')} />
      <span className="text-sm font-medium">{eta.due ? t('f.prealert.bannerDue', { line }) : t('f.prealert.banner', { eta: eta.text, line })}</span>
      {p.simulated && <SimulatedTag tooltip={t('f.prealert.simulatedHint')} />}
      <button type="button" disabled={pending} onClick={() => start(p.id)} className="ml-1 rounded-lg bg-accent px-3 py-1 text-xs font-medium text-bg hover:opacity-90 disabled:opacity-60">
        {t('f.prealert.start')}
      </button>
    </div>
  )
}

export default function PrealertBanners() {
  const { pathname } = useLocation()
  const list = usePrealerts('en_route')
  const now = useNow() + (list.data?.offsetMs ?? 0)
  const items = list.data?.prealerts ?? []
  if (pathname.startsWith('/prealert') || items.length === 0) return null
  return (
    <div className="pointer-events-none fixed left-4 top-[4.5rem] lg:left-[15rem] z-40 flex max-w-[min(36rem,calc(100vw-2rem))] flex-col gap-2">
      {items.slice(0, 3).map((p) => <Banner key={p.id} p={p} now={now} />)}
    </div>
  )
}
