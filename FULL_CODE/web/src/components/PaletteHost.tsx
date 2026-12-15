import { lazy, Suspense, useEffect } from 'react'
import { useUi } from '@/store/ui'

const load = () => import('./CommandPalette')
const CommandPalette = lazy(load)

/** Ctrl/⌘+K toggles the palette; its code (cmdk) loads the first time it opens. */
export function PaletteHost() {
  const open = useUi((s) => s.paletteOpen)
  const opened = useUi((s) => s.paletteOpened)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        useUi.getState().setPaletteOpen(!useUi.getState().paletteOpen)
      }
    }
    window.addEventListener('keydown', onKey)
    // Fetch the palette shortly after first paint, so keys typed right after Ctrl+K are not lost.
    const prefetch = setTimeout(() => void load(), 1500)
    return () => {
      window.removeEventListener('keydown', onKey)
      clearTimeout(prefetch)
    }
  }, [])

  if (!open && !opened) return null
  return (
    <Suspense fallback={null}>
      <CommandPalette />
    </Suspense>
  )
}
