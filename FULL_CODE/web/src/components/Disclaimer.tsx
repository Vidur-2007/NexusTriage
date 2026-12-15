import { ShieldCheck } from 'lucide-react'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

export function Disclaimer({ className }: { className?: string }) {
  const t = useT()
  return (
    <p className={cn('flex items-start gap-2 text-xs text-muted', className)}>
      <ShieldCheck aria-hidden className="mt-0.5 size-3.5 shrink-0" />
      <span>{t('disclaimer')}</span>
    </p>
  )
}
