import { Command } from 'cmdk'
import { Contrast, Presentation, Focus, Gauge, Languages, ListChecks, Moon, Stethoscope, Sun, UserRound } from 'lucide-react'
import { useNavigate } from 'react-router'
import { useDemoCases } from '@/api/hooks'
import type { MotionLevel } from '@/design/motion'
import { useT } from '@/i18n'
import { NAV } from '@/layouts/nav'
import { useUi, type Lang } from '@/store/ui'
import { LevelBadge } from './LevelBadge'

const item = 'flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm text-muted aria-selected:bg-raised aria-selected:text-text'
const group = 'px-1 py-1 [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-2 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-muted'

/** Ctrl/Cmd+K: go to a page, load a demo case, toggle focus mode, switch role, language, motion level, theme. */
/** Every typed word must start a word of the item (cmdk's default fuzzy match lets "demo" hit "moDEl card"). */
function wordFilter(value: string, search: string): number {
  const words = value.toLowerCase().split(/[\s/·'.,-]+/)
  const terms = search.toLowerCase().trim().split(/\s+/).filter(Boolean)
  if (!terms.length) return 1
  if (!terms.every((t) => words.some((w) => w.startsWith(t)))) return 0
  return words[0]?.startsWith(terms[0]!) ? 1 : 0.5
}

/** Loaded on first open by PaletteHost (keeps cmdk out of the first paint). */
export default function CommandPalette() {
  const ui = useUi()
  const t = useT()
  const navigate = useNavigate()
  const demo = useDemoCases()

  const run = (fn: () => void) => {
    fn()
    ui.setPaletteOpen(false)
  }

  return (
    <Command.Dialog
      open={ui.paletteOpen}
      onOpenChange={ui.setPaletteOpen}
      label="Command palette"
      filter={wordFilter}
      overlayClassName="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm"
      contentClassName="fixed left-1/2 top-[12vh] z-50 w-[min(94vw,36rem)] -translate-x-1/2 overflow-hidden rounded-[14px] border hairline bg-surface shadow-2xl"
    >
      <Command.Input placeholder={t('palette.hint')} className="h-14 w-full border-b hairline bg-transparent px-4 text-[15px] outline-none placeholder:text-muted" />
      <Command.List className="max-h-[60vh] overflow-y-auto p-1">
        <Command.Empty className="px-4 py-6 text-center text-sm text-muted">No match.</Command.Empty>
        <Command.Group heading="Go to" className={group}>
          {NAV.map(({ to, label, icon: Icon }) => (
            <Command.Item key={to} value={`go ${t(label)} ${to}`} onSelect={() => run(() => navigate(to))} className={item}>
              <Icon aria-hidden className="size-4" /> {t(label)}
            </Command.Item>
          ))}
        </Command.Group>
        {demo.data && (
          <Command.Group heading="Demo cases" className={group}>
            {demo.data.map((c) => (
              <Command.Item
                key={c.id}
                value={`demo case ${c.id} ${c.title}`}
                onSelect={() =>
                  run(() => {
                    ui.setPendingDemo(c.id)
                    navigate('/console')
                  })
                }
                className={item}
              >
                <ListChecks aria-hidden className="size-4" />
                <span className="flex-1 truncate">{c.id}. {c.title}</span>
                <LevelBadge level={c.expected.level} size="sm" />
              </Command.Item>
            ))}
          </Command.Group>
        )}
        <Command.Group heading="Settings" className={group}>
          <Command.Item
            value="demo mode presentation judges"
            onSelect={() =>
              run(() => {
                const on = !ui.demoMode
                ui.setDemoMode(on)
                if (on) {
                  navigate('/console')
                  ui.setPendingDemo(1)
                }
              })
            }
            className={item}
          >
            <Presentation aria-hidden className="size-4" /> {ui.demoMode ? 'Leave demo mode' : 'Start demo mode (8 cases in order)'}
          </Command.Item>
          <Command.Item value="toggle focus mode" onSelect={() => run(ui.toggleFocus)} className={item}><Focus aria-hidden className="size-4" /> {ui.focusMode ? 'Leave' : 'Enter'} focus mode</Command.Item>
          {(['nurse', 'doctor'] as const).map((r) => (
            <Command.Item key={r} value={`role ${r}`} onSelect={() => run(() => ui.setRole(r))} className={item}>
              {r === 'nurse' ? <UserRound aria-hidden className="size-4" /> : <Stethoscope aria-hidden className="size-4" />} Role: {t(r === 'nurse' ? 'role.nurse' : 'role.doctor')}{ui.role === r && ' ✓'}
            </Command.Item>
          ))}
          {([['en', 'English'], ['hi', 'हिन्दी (Hindi)'], ['te', 'తెలుగు (Telugu)']] as Array<[Lang, string]>).map(([l, name]) => (
            <Command.Item key={l} value={`language ${name} ${l}`} onSelect={() => run(() => ui.setLang(l))} className={item}><Languages aria-hidden className="size-4" /> Language: {name}{ui.lang === l && ' ✓'}</Command.Item>
          ))}
          {(['full', 'clinical', 'reduced'] as MotionLevel[]).map((m) => (
            <Command.Item key={m} value={`motion ${m}`} onSelect={() => run(() => ui.setMotion(m))} className={item}><Gauge aria-hidden className="size-4" /> Motion: {m}{ui.motion === m && ' ✓'}</Command.Item>
          ))}
          <Command.Item value="theme toggle light dark" onSelect={() => run(() => ui.setTheme(ui.theme === 'dark' ? 'light' : 'dark'))} className={item}>
            {ui.theme === 'dark' ? <Sun aria-hidden className="size-4" /> : <Moon aria-hidden className="size-4" />} {ui.theme === 'dark' ? 'Light' : 'Dark'} theme <Contrast aria-hidden className="ml-auto size-3.5 opacity-50" />
          </Command.Item>
        </Command.Group>
      </Command.List>
    </Command.Dialog>
  )
}
