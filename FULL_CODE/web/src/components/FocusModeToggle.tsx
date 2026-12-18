import { Focus } from 'lucide-react'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useUi } from '@/store/ui'

export function FocusModeToggle() {
  const { focusMode, toggleFocus } = useUi()
  const t = useT()
  return (
    <button
      type="button"
      aria-pressed={focusMode}
      onClick={toggleFocus}
      className={cn('inline-flex h-9 items-center gap-2 rounded-full border px-3 text-sm', focusMode ? 'border-accent bg-accent/10 text-accent' : 'hairline text-muted hover:text-text')}
    >
      <Focus aria-hidden className="size-4" /> {t('focus.mode')}
    </button>
  )
}
