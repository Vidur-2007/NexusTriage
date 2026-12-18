/**
 * F43 (L2): the console consent tick. The intake slot sets it (or a loaded kiosk draft does); the result
 * slot records it for the triaged visit (stored and audited) and resets it for the next patient.
 */
import { useMutation } from '@tanstack/react-query'
import { useSyncExternalStore } from 'react'
import { post } from '../client'

let given = false
const listeners = new Set<() => void>()

export function setConsent(value: boolean): void {
  given = value
  for (const fn of listeners) fn()
}

export const getConsent = () => given

export function useConsentTick(): [boolean, (v: boolean) => void] {
  const value = useSyncExternalStore((fn) => (listeners.add(fn), () => listeners.delete(fn)), getConsent, () => false)
  return [value, setConsent]
}

export interface ConsentRecord {
  visit_id: string
  given: boolean
  source: string
  role: string
  at: string
}

export const useRecordConsent = () =>
  useMutation({ mutationFn: (body: { visit_id: string; given: boolean; role: string }) => post<ConsentRecord>('/consent', body) })
