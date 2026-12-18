/** F42 (L2): "Large text": root font 120%, remembered on this device. */
import { useEffect, useSyncExternalStore } from 'react'

const KEY = 'nexus-large-text'
const SCALE = '120%' // config/features/a11y.yaml large_text_scale
const listeners = new Set<() => void>()

function read(): boolean {
  try {
    return localStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

export function setLargeText(on: boolean): void {
  try {
    localStorage.setItem(KEY, on ? '1' : '0')
  } catch {
    /* private mode */
  }
  for (const fn of listeners) fn()
}

function subscribe(fn: () => void) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

/** The setting, applied to the root font size while the caller is mounted. */
export function useLargeText(): [boolean, (on: boolean) => void] {
  const on = useSyncExternalStore(subscribe, read, () => false)
  useEffect(() => {
    document.documentElement.style.fontSize = on ? SCALE : ''
  }, [on])
  return [on, setLargeText]
}
