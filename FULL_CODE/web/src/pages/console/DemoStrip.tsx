import { Check, ChevronLeft, ChevronRight, Presentation, X } from 'lucide-react'
import { motion } from 'motion/react'
import type { DemoCase, LevelOrAbstain } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

interface Props {
  cases: DemoCase[] | undefined
  /** Level on screen for the loaded case (null until triaged). */
  level: LevelOrAbstain | null
  onPick: (c: DemoCase) => void
}

const Kbd = ({ children }: { children: string }) => <kbd className="tabular rounded border hairline bg-bg/60 px-1.5 py-0.5 text-[11px] text-text">{children}</kbd>

/** Demo mode (master spec Section 12): the 8 cases in order, what each one shows, and the keys to drive it.
 *  On desktop it sits over the result column, so the form and its Triage button stay uncovered. */
export function DemoStrip({ cases, level, onPick }: Props) {
  const t = useT()
  const current = useUi((s) => s.demoCase)
  const exit = () => useUi.getState().setDemoMode(false)
  const c = cases?.find((d) => d.id === current)
  const idx = c ? cases!.indexOf(c) : -1
  const go = (i: number) => {
    const next = cases?.[i]
    if (next) onPick(next)
  }
  const matches = c && level != null && String(level) === String(c.expected.level)

  return (
    <motion.aside
      aria-label="Demo mode"
      initial={{ y: 40, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      className="no-print glass fixed inset-x-3 bottom-[68px] z-30 mx-auto max-w-5xl rounded-[14px] border border-accent/30 px-4 py-3 shadow-2xl lg:inset-x-auto lg:bottom-4 lg:right-6 lg:w-[min(48rem,calc(100vw-48rem))]"
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <span className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-accent">
          <Presentation aria-hidden className="size-4" /> {t('demo.mode')} {c ? `${c.id} / ${cases!.length}` : ''}
        </span>
        <div className="min-w-0 flex-1">
          {c ? (
            <>
              <p className="truncate text-sm font-medium">{c.title}</p>
              <p className="truncate text-xs text-muted">{c.shows}</p>
            </>
          ) : (
            <p className="text-sm text-muted">{cases ? t('demo.pressN') : t('demo.needData')}</p>
          )}
        </div>
        {c && (
          <div className="flex items-center gap-2 text-xs text-muted">
            {t('demo.expected')} <LevelBadge level={c.expected.level} size="sm" />
            {matches && <Check aria-label={t('demo.matches')} className="size-4 text-l4" />}
          </div>
        )}
        <div className="flex items-center gap-1">
          <button type="button" onClick={() => go(idx - 1)} disabled={idx <= 0} aria-label={t('demo.prev')} className="rounded-lg p-2 text-muted hover:bg-raised hover:text-text disabled:opacity-30">
            <ChevronLeft aria-hidden className="size-4" />
          </button>
          <button type="button" onClick={() => go(idx + 1)} disabled={!cases || idx >= cases.length - 1} aria-label={t('demo.next')} className="rounded-lg p-2 text-muted hover:bg-raised hover:text-text disabled:opacity-30">
            <ChevronRight aria-hidden className="size-4" />
          </button>
          <button type="button" onClick={exit} aria-label={t('demo.leave')} className="rounded-lg p-2 text-muted hover:bg-raised hover:text-text">
            <X aria-hidden className="size-4" />
          </button>
        </div>
      </div>
      <p className="mt-2 hidden flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted md:flex">
        <span><Kbd>Alt+N</Kbd> {t('demo.k.next')}</span>
        <span><Kbd>Alt+P</Kbd> {t('demo.k.prev')}</span>
        <span><Kbd>Enter</Kbd> {t('demo.k.triage')}</span>
        <span><Kbd>Alt+1…8</Kbd> {t('demo.k.jump')}</span>
        <span><Kbd>Esc</Kbd> {t('demo.k.clear')}</span>
        <span className="hidden xl:inline"><Kbd>Ctrl K</Kbd> {t('demo.k.pages')}</span>
      </p>
    </motion.aside>
  )
}
