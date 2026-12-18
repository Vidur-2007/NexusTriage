/** Glob result → slots sorted by `order` (see slots.tsx). Kept apart so slots.tsx exports only components. */
import type { ComponentType } from 'react'

export interface SlotModule<P> {
  default?: ComponentType<P>
  order?: number
}

export interface Slot<P> {
  id: string
  order: number
  Component: ComponentType<P>
}

/** Glob result → slots sorted by `order`, then file name. Files without a default export are skipped. */
export function collectSlots<P>(modules: Record<string, SlotModule<P>>): Slot<P>[] {
  return Object.entries(modules)
    .flatMap(([path, mod]) => (mod.default ? [{ id: path.split('/').pop()!.replace(/\.tsx?$/, ''), order: mod.order ?? 100, Component: mod.default }] : []))
    .sort((a, b) => a.order - b.order || a.id.localeCompare(b.id))
}
