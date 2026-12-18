/** F42: the header's "Large text" toggle (root font 120%). */
import { useLargeText } from '@/api/features/l2-a11y'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

export function LargeTextToggle({ className }: { className?: string }) {
  const t = useT()
  const [on, set] = useLargeText()
  return (
    <button
      type="button"
      aria-pressed={on}
      aria-label={t('f.a11y.largeText')}
      title={t('f.a11y.largeText')}
      onClick={() => set(!on)}
      className={cn('inline-flex h-9 min-w-9 items-center justify-center rounded-full border hairline px-2 text-sm font-semibold', on ? 'border-accent bg-accent text-bg' : 'text-muted hover:text-text', className)}
    >
      A<span aria-hidden className="text-[0.7em]">+</span>
    </button>
  )
}
