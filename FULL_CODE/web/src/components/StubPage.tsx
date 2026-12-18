/** Placeholder for a feature page the owner laptop has not built yet (scaffold, 00-OVERALL-SPEC.md Section 4.2). */
import { Construction } from 'lucide-react'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'

export function StubPage({ title, owner, fullScreen = false }: { title: MessageKey; owner: 'L1' | 'L2' | 'L3'; fullScreen?: boolean }) {
  const t = useT()
  return (
    <div className={cn('grid place-items-center p-8 text-center', fullScreen ? 'min-h-dvh bg-bg text-text' : 'min-h-[50vh]')}>
      <div>
        <Construction aria-hidden className="mx-auto size-8 text-muted" />
        <h1 className="mt-3 font-display text-2xl font-semibold tracking-tight">{t(title)}</h1>
        <p className="mt-1 text-sm text-muted">{t('stub.comingSoon')}</p>
        <p className="tabular mt-3 text-[11px] text-muted">{owner}</p>
      </div>
    </div>
  )
}
