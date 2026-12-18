/**
 * F29 outbox: triage requests made while the server was unreachable, in IndexedDB. On reconnect they are
 * sent in the order they were made (each keeps the arrival time it was entered at), one at a time; the
 * first failure that is not a refusal (no server, a 5xx) stops the run and keeps the rest. A request the server rejects (4xx) is taken
 * out and reported, so it cannot block the rest. Owner: L1 (01-LAPTOP-1-SPEC.md F29).
 */
import { useSyncExternalStore } from 'react'
import { ApiError, get, post } from '@/api/client'
import type { TriageRequest, TriageResult } from '@/api/types'
import { outboxAdd, outboxAll, outboxDelete } from './store'

export interface OutboxItem { id: number; saved_at: string; request: TriageRequest; floor: number | null }
export interface FlushReport { sent: { item: OutboxItem; result: TriageResult }[]; rejected: { item: OutboxItem; detail: string }[]; left: number }

let count = 0
let sending = false
const listeners = new Set<() => void>()
const notify = () => listeners.forEach((l) => l())

async function recount(): Promise<number> {
  count = (await outboxAll<OutboxItem>().catch(() => [])).length
  notify()
  return count
}

/** Local wall time as the API's naive ISO (2026-08-25T09:00:00). */
export function localIso(d = new Date()): string {
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 19)
}

/** The server cannot be reached: a network error, a proxy error, or a health probe that fails too. */
export async function isUnreachable(error: unknown): Promise<boolean> {
  if (!(error instanceof ApiError)) return true
  if (error.status < 500) return false
  return get('/health').then(
    () => false,
    () => true,
  )
}

export async function addToOutbox(request: TriageRequest, floor: number | null): Promise<number> {
  const id = await outboxAdd({ saved_at: new Date().toISOString(), request: { ...request, arrival_ts: request.arrival_ts ?? localIso() }, floor })
  await recount()
  return id
}

export const outboxItems = () => outboxAll<OutboxItem>()

let flushing: Promise<FlushReport> | undefined

/** Send every waiting request in order. Concurrent calls share one run. */
export function flushOutbox(send: (r: TriageRequest) => Promise<TriageResult> = (r) => post<TriageResult>('/triage', r)): Promise<FlushReport> {
  if (!flushing) {
    sending = true
    notify()
  }
  flushing ??= (async () => {
    const report: FlushReport = { sent: [], rejected: [], left: 0 }
    const items = (await outboxAll<OutboxItem>()).sort((a, b) => a.id - b.id)
    for (const [i, item] of items.entries()) {
      try {
        report.sent.push({ item, result: await send(item.request) })
        await outboxDelete(item.id)
      } catch (e) {
        // Only a request the server read and refused is dropped; any other failure keeps it for later.
        if (!(e instanceof ApiError) || e.status >= 500) {
          report.left = items.length - i
          break
        }
        report.rejected.push({ item, detail: e instanceof ApiError ? String(e.detail) : String(e) })
        await outboxDelete(item.id)
      }
    }
    await recount()
    return report
  })().finally(() => {
    flushing = undefined
    sending = false
    notify()
  })
  return flushing
}

function subscribe(cb: () => void) {
  listeners.add(cb)
  if (listeners.size === 1) void recount()
  return () => listeners.delete(cb)
}

/** How many requests are waiting (live). */
export function useOutboxCount(): number {
  return useSyncExternalStore(subscribe, () => count, () => 0)
}

/** Whether a send run is in progress (live). */
export function useOutboxSending(): boolean {
  return useSyncExternalStore(subscribe, () => sending, () => false)
}
