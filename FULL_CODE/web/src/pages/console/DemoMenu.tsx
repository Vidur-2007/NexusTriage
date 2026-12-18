import * as Popover from '@radix-ui/react-dialog'
import { ListChecks } from 'lucide-react'
import type { DemoCase } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { useT } from '@/i18n'

/** Demo cases (master Section 12): menu + Alt+1..8. Uses a non-modal dialog as a lightweight popover. */
export function DemoMenu({ cases, onPick, error }: { cases: DemoCase[] | undefined; onPick: (c: DemoCase) => void; error?: string }) {
  const t = useT()
  return (
    <Popover.Root modal={false}>
      <Popover.Trigger className="inline-flex h-9 items-center gap-2 rounded-full border hairline px-3 text-sm text-muted hover:text-text">
        <ListChecks aria-hidden className="size-4" /> {t('demo.cases')}
        <kbd className="tabular rounded border hairline px-1 text-[11px]">Alt 1–8</kbd>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          aria-describedby={undefined}
          className="fixed right-4 top-28 z-50 w-[min(92vw,26rem)] rounded-[14px] border hairline bg-surface p-2 shadow-2xl"
        >
          <Popover.Title className="px-2 py-1 text-xs font-medium uppercase tracking-wider text-muted">{t('demo.cases')}</Popover.Title>
          {error && <p className="p-2 text-sm text-l2">{error}</p>}
          <ul>
            {cases?.map((c) => (
              <li key={c.id}>
                <Popover.Close asChild>
                  <button onClick={() => onPick(c)} className="flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left text-sm hover:bg-raised">
                    <kbd className="tabular w-5 shrink-0 text-center text-xs text-muted">{c.id}</kbd>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate">{c.title}</span>
                      <span className="block truncate text-xs text-muted">{c.shows}</span>
                    </span>
                    <LevelBadge level={c.expected.level} size="sm" />
                  </button>
                </Popover.Close>
              </li>
            ))}
          </ul>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}
