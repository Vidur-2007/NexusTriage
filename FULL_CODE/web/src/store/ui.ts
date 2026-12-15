/** UI state (zustand, persisted): role, motion level, language, theme, focus mode, demo mode. */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { Role } from '@/api/types'
import type { MotionLevel } from '@/design/motion'

export type Lang = 'en' | 'hi' | 'te'
export type Theme = 'dark' | 'light'

export interface UiState {
  role: Role
  motion: MotionLevel
  lang: Lang
  theme: Theme
  focusMode: boolean
  paletteOpen: boolean
  /** True once the palette has opened (its lazy code stays mounted for the close animation). */
  paletteOpened: boolean
  /** Demo case chosen elsewhere (command palette) for the console to load on arrival. */
  pendingDemo: number | null
  /** Demo mode (palette): on-screen strip on the console that steps through the 8 cases in order. */
  demoMode: boolean
  /** Demo case currently in the console form (not persisted). */
  demoCase: number | null
  setRole: (role: Role) => void
  setMotion: (motion: MotionLevel) => void
  setLang: (lang: Lang) => void
  setTheme: (theme: Theme) => void
  toggleFocus: () => void
  setPaletteOpen: (open: boolean) => void
  setPendingDemo: (id: number | null) => void
  setDemoMode: (on: boolean) => void
  setDemoCase: (id: number | null) => void
}

export const useUi = create<UiState>()(
  persist(
    (set) => ({
      role: 'nurse',
      motion: 'full',
      lang: 'en',
      theme: 'dark',
      focusMode: false,
      paletteOpen: false,
      paletteOpened: false,
      pendingDemo: null,
      demoMode: false,
      demoCase: null,
      setRole: (role) => set({ role }),
      setMotion: (motion) => set({ motion }),
      setLang: (lang) => set({ lang }),
      setTheme: (theme) => set({ theme }),
      toggleFocus: () => set((s) => ({ focusMode: !s.focusMode })),
      setPaletteOpen: (paletteOpen) => set((s) => ({ paletteOpen, paletteOpened: s.paletteOpened || paletteOpen })),
      setPendingDemo: (pendingDemo) => set({ pendingDemo }),
      setDemoMode: (demoMode) => set({ demoMode, demoCase: null }),
      setDemoCase: (demoCase) => set({ demoCase }),
    }),
    {
      name: 'nexus-ui',
      partialize: ({ role, motion, lang, theme, focusMode, demoMode }) => ({ role, motion, lang, theme, focusMode, demoMode }),
    },
  ),
)
