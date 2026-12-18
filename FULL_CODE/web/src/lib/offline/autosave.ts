/**
 * F29 form autosave: every change to the console form goes to localStorage, so a reload, a crash or a
 * closed tab loses nothing; on the next load the console offers "Restore unsaved form?". Cleared once
 * the form is triaged, put in the outbox, or cleared. Owner: L1 (01-LAPTOP-1-SPEC.md F29).
 */
import type { IntakeInput } from '@/pages/console/schema'
import { EMPTY_FORM } from '@/pages/console/schema'

export const AUTOSAVE_KEY = 'nexus.console.autosave'
export interface Saved { saved_at: string; values: IntakeInput }

const blank = (values: IntakeInput) =>
  Object.entries(values).every(([k, v]) => v == null || v === '' || v === (EMPTY_FORM as Record<string, unknown>)[k])

export function saveForm(values: IntakeInput): void {
  try {
    if (blank(values)) localStorage.removeItem(AUTOSAVE_KEY)
    else localStorage.setItem(AUTOSAVE_KEY, JSON.stringify({ saved_at: new Date().toISOString(), values } satisfies Saved))
  } catch {
    // storage full or blocked: autosave is a convenience only
  }
}

export function loadSaved(): Saved | null {
  try {
    const raw = localStorage.getItem(AUTOSAVE_KEY)
    const saved = raw ? (JSON.parse(raw) as Saved) : null
    return saved && !blank(saved.values) ? saved : null
  } catch {
    return null
  }
}

export function clearSaved(): void {
  try {
    localStorage.removeItem(AUTOSAVE_KEY)
  } catch {
    // ignore
  }
}
