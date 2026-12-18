/**
 * Feature feed (docs/specs/features/00-OVERALL-SPEC.md Section 4.2): every event on `/api/queue/stream`,
 * including feature events `{ "type": "<feature>.<verb>", … }` next to the queue's upsert/remove.
 *
 * `useFeed(handler, types?)` calls `handler` for each event whose type is listed (`'alerts.raised'`, or a
 * whole feature with `'alerts.*'`); no `types` means every event. All subscribers share one WebSocket,
 * opened by the first and closed when the last unmounts, with the same back-off reconnect as ws.ts.
 */
import { useEffect, useRef } from 'react'
import { wsUrl } from './client'

export interface FeedEvent {
  type: string
  [key: string]: unknown
}

type Listener = (event: FeedEvent) => void

const listeners = new Set<Listener>()
let socket: WebSocket | undefined
let retry: ReturnType<typeof setTimeout> | undefined
let attempt = 0

/** Whether `type` is one of `types` (exact, or `feature.*` for every verb of a feature). */
export function matchesType(type: string, types?: readonly string[]): boolean {
  if (!types || types.length === 0) return true
  return types.some((t) => t === type || (t.endsWith('.*') && type.startsWith(t.slice(0, -1))))
}

function connect() {
  const ws = new WebSocket(wsUrl('/queue/stream'))
  socket = ws
  ws.onopen = () => {
    attempt = 0
  }
  ws.onmessage = (msg) => {
    let event: FeedEvent
    try {
      event = JSON.parse(String(msg.data)) as FeedEvent
    } catch {
      return
    }
    if (typeof event?.type !== 'string') return
    for (const fn of [...listeners]) {
      try {
        fn(event)
      } catch (err) {
        console.error('feed listener failed', err)
      }
    }
  }
  ws.onclose = () => {
    if (socket !== ws || listeners.size === 0) return
    attempt += 1
    retry = setTimeout(connect, Math.min(8000, 500 * 2 ** attempt))
  }
}

/** Add a raw listener; returns the unsubscribe function. */
export function subscribeFeed(fn: Listener): () => void {
  listeners.add(fn)
  if (!socket) connect()
  return () => {
    listeners.delete(fn)
    if (listeners.size === 0) {
      clearTimeout(retry)
      const ws = socket
      socket = undefined
      ws?.close()
    }
  }
}

export function useFeed(handler: (event: FeedEvent) => void, types?: readonly string[]): void {
  const handlerRef = useRef(handler)
  const typesRef = useRef(types)
  useEffect(() => {
    handlerRef.current = handler
    typesRef.current = types
  })
  useEffect(
    () =>
      subscribeFeed((event) => {
        if (matchesType(event.type, typesRef.current)) handlerRef.current(event)
      }),
    [],
  )
}
