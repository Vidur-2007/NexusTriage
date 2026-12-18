/**
 * "Simulated" pill (docs/specs/features/00-OVERALL-SPEC.md Section 7): put it next to every number or
 * control that is not from the data pack or from a real click (rooms, rosters, injected demo events,
 * twin scenarios, auto-acknowledged alerts). `tooltip` says what is simulated.
 */
import { FlaskConical } from 'lucide-react'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

export function SimulatedTag({ tooltip, className }: { tooltip?: string; className?: string }) {
  const t = useT()
  const hint = tooltip ?? t('simulated.hint')
  return (
    <span
      title={hint}
      data-simulated
      className={cn('inline-flex items-center gap-1 rounded-full border border-violet/50 bg-violet/15 px-2 py-0.5 text-[11px] font-medium text-text', className)}
    >
      <FlaskConical aria-hidden className="size-3" />
      {t('simulated.label')}
      <span className="sr-only">: {hint}</span>
    </span>
  )
}
