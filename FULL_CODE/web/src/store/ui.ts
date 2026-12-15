/** UI state (zustand, persisted): role, motion level, language, theme, focus mode. */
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
  setRole: (role: Role) => void
  setMotion: (motion: MotionLevel) => void
  setLang: (lang: Lang) => void
  setTheme: (theme: Theme) => void
  toggleFocus: () => void
  setPaletteOpen: (open: boolean) => void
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
      setRole: (role) => set({ role }),
      setMotion: (motion) => set({ motion }),
      setLang: (lang) => set({ lang }),
      setTheme: (theme) => set({ theme }),
      toggleFocus: () => set((s) => ({ focusMode: !s.focusMode })),
      setPaletteOpen: (paletteOpen) => set({ paletteOpen }),
    }),
    {
      name: 'nexus-ui',
      partialize: ({ role, motion, lang, theme, focusMode }) => ({ role, motion, lang, theme, focusMode }),
    },
  ),
)
