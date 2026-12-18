import { Moon, Search, Sun } from 'lucide-react'
import { motion } from 'motion/react'
import { NavLink } from 'react-router'
import { useHealth, useMetrics } from '@/api/hooks'
import { USE_MOCKS } from '@/api/client'
import { useAuthMe } from '@/api/features/l2-auth'
import { Disclaimer } from '@/components/Disclaimer'
import { OfflineBanner } from '@/components/OfflineBanner'
import { OverlaySlots } from '@/components/slots/OverlaySlots'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useMotionLevel } from '@/lib/useMotionLevel'
import { LargeTextToggle } from '@/pages/login/LargeTextToggle'
import { SessionBadge } from '@/pages/login/SessionBadge'
import { useUi, type Lang } from '@/store/ui'
import { AnimatedOutlet } from './AnimatedOutlet'
import { NAV, NAV_GROUPS } from './nav'

function RoleSwitch() {
  const { role, setRole } = useUi()
  const t = useT()
  return (
    <div role="radiogroup" aria-label="Role" className="flex rounded-full border hairline p-0.5 text-xs">
      {(['nurse', 'doctor'] as const).map((r) => (
        <button
          key={r}
          role="radio"
          aria-checked={role === r}
          onClick={() => setRole(r)}
          className={cn('relative rounded-full px-3 py-1.5 transition-colors', role === r ? 'text-bg' : 'text-muted hover:text-text')}
        >
          {role === r && <motion.span layoutId="role-pill" className="absolute inset-0 rounded-full bg-accent" transition={{ type: 'spring', stiffness: 400, damping: 30 }} />}
          <span className="relative">{t(r === 'nurse' ? 'role.nurse' : 'role.doctor')}</span>
        </button>
      ))}
    </div>
  )
}

function TopBar() {
  const { theme, setTheme, lang, setLang, setPaletteOpen } = useUi()
  const t = useT()
  const signIn = useAuthMe().data?.enabled // L2 F18: name and role instead of the role switch
  return (
    <header className="no-print sticky top-0 z-30 flex h-14 items-center gap-3 border-b hairline bg-bg/80 px-4 backdrop-blur-md">
      <NavLink to="/" className="font-display text-lg font-semibold tracking-tight lg:hidden">
        Nexus<span className="text-accent">.</span>
      </NavLink>
      <button
        onClick={() => setPaletteOpen(true)}
        className="ml-auto hidden h-9 items-center gap-2 rounded-full border hairline px-3 text-sm text-muted hover:text-text sm:flex lg:ml-0"
      >
        <Search aria-hidden className="size-4" />
        {t('palette.hint')}
        <kbd className="tabular ml-4 rounded border hairline px-1.5 text-[11px]">Ctrl K</kbd>
      </button>
      <div className="ml-auto flex items-center gap-2">
        {USE_MOCKS && (
          <span className="hidden rounded-full border border-violet/50 bg-violet/15 px-2 py-1 text-[11px] font-medium text-text md:inline" title="VITE_USE_MOCKS=true">
            mock API
          </span>
        )}
        <label className="sr-only" htmlFor="lang">Language</label>
        <select
          id="lang"
          value={lang}
          onChange={(e) => setLang(e.target.value as Lang)}
          className="h-9 rounded-full border hairline bg-transparent px-2 text-xs"
        >
          <option value="en">EN</option>
          <option value="hi">हिं</option>
          <option value="te">తె</option>
        </select>
        {signIn ? <SessionBadge /> : <RoleSwitch />}
        <LargeTextToggle />
        <button
          aria-label={t('theme.toggle')}
          onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
          className="grid size-9 place-items-center rounded-full border hairline text-muted hover:text-text"
        >
          {theme === 'dark' ? <Sun className="size-4" /> : <Moon className="size-4" />}
        </button>
      </div>
    </header>
  )
}

function Sidebar() {
  const t = useT()
  return (
    <nav aria-label="Main" className="no-print sticky top-0 hidden h-dvh w-56 shrink-0 flex-col border-r hairline bg-surface/60 px-3 py-4 lg:flex">
      <NavLink to="/" className="mb-6 px-3 font-display text-xl font-semibold tracking-tight">
        Nexus<span className="text-accent">.</span>
        <span className="ml-1 text-sm font-normal text-muted">Triage</span>
      </NavLink>
      <div className="-mx-1 flex flex-col gap-4 overflow-y-auto px-1">
        {NAV_GROUPS.map((g) => (
          <section key={g.id} aria-labelledby={`nav-${g.id}`}>
            <h2 id={`nav-${g.id}`} className="mb-1 px-3 text-[10px] font-medium uppercase tracking-wider text-muted/80">{t(g.label)}</h2>
            <ul className="flex flex-col gap-0.5">
              {NAV.filter((n) => n.group === g.id).map(({ to, label, icon: Icon }) => (
                <li key={to}>
                  <NavLink
                    to={to}
                    className={({ isActive }) =>
                      cn('relative flex items-center gap-3 rounded-lg px-3 py-1.5 text-sm transition-colors', isActive ? 'text-text' : 'text-muted hover:text-text')
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && (
                          <motion.span layoutId="nav-active" className="absolute inset-0 rounded-lg bg-raised" transition={{ type: 'spring', stiffness: 400, damping: 30 }}>
                            <span aria-hidden className="absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-accent" />
                          </motion.span>
                        )}
                        <Icon aria-hidden className={cn('relative size-4', isActive && 'text-accent')} />
                        <span className="relative">{t(label)}</span>
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      <NavLink to="/" className="mt-auto rounded-lg px-3 py-2 text-xs text-muted hover:text-text">
        ← {t('nav.landing')}
      </NavLink>
    </nav>
  )
}

function BottomTabs() {
  const t = useT()
  return (
    <nav aria-label="Main" className="no-print fixed inset-x-0 bottom-0 z-30 flex border-t hairline bg-surface/95 backdrop-blur-md lg:hidden">
      {NAV.filter((n) => n.mobile).map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          className={({ isActive }) => cn('flex min-h-14 flex-1 flex-col items-center justify-center gap-1 text-[11px]', isActive ? 'text-accent' : 'text-muted')}
        >
          <Icon aria-hidden className="size-5" />
          {t(label)}
        </NavLink>
      ))}
    </nav>
  )
}

function Footer() {
  const metrics = useMetrics()
  const health = useHealth()
  const score = metrics.data?.score
  return (
    <footer className="no-print mt-10 flex flex-col gap-2 border-t hairline px-4 py-4 pb-20 text-xs text-muted md:flex-row md:items-center md:justify-between lg:pb-4">
      <Disclaimer />
      <div className="tabular flex shrink-0 gap-4">
        {score && (
          <span>
            Emergency recall (holdout) <strong className="text-text">{(score.emergency_recall * 100).toFixed(1)}%</strong>
          </span>
        )}
        {health.data && <span>models {health.data.versions.models}</span>}
      </div>
    </footer>
  )
}

export function AppLayout() {
  const level = useMotionLevel('work')
  return (
    <div className="flex min-h-dvh">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-accent focus:px-3 focus:py-2 focus:text-bg">
        Skip to content
      </a>
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <OfflineBanner />
        <main id="main" className="flex-1 px-4 py-6 md:px-6 xl:px-10">
          <AnimatedOutlet level={level} />
        </main>
        <Footer />
      </div>
      <BottomTabs />
      <OverlaySlots />
    </div>
  )
}
