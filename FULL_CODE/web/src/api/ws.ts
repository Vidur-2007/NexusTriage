/** Live queue: initial GET + WebSocket upserts/removes into the react-query cache, with reconnect. */
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { wsUrl } from './client'
import { keys } from './hooks'
import type { QueueEvent, QueueItem } from './types'

const LANE_RANK: Record<string, number> = { '1': 0, ABSTAIN: 1, '2': 2, '3': 3, '4': 4, '5': 5 }

export function sortQueue(items: QueueItem[]): QueueItem[] {
  return [...items].sort(
    (a, b) =>
      LANE_RANK[String(a.level)]! - LANE_RANK[String(b.level)]! ||
      Number(b.overdue) - Number(a.overdue) ||
      a.arrival_ts.localeCompare(b.arrival_ts),
  )
}

/** Queue events only: feature events on the same stream (`alerts.raised`, …; see feed.ts) never touch the queue cache. */
export function isQueueEvent(event: { type?: unknown; item?: unknown }): event is QueueEvent {
  return (event.type === 'upsert' || event.type === 'remove') && typeof event.item === 'object' && event.item !== null
}

export function applyQueueEvent(items: QueueItem[], event: QueueEvent): QueueItem[] {
  const rest = items.filter((i) => i.visit_id !== event.item.visit_id)
  return sortQueue(event.type === 'remove' ? rest : [...rest, event.item])
}

export type StreamState = 'connecting' | 'live' | 'offline'

export function useQueueStream(enabled = true): StreamState {
  const qc = useQueryClient()
  const [status, setStatus] = useState<StreamState>('connecting')
  useEffect(() => {
    if (!enabled) return
    let socket: WebSocket | undefined
    let retry: ReturnType<typeof setTimeout> | undefined
    let closed = false
    let attempt = 0
    const connect = () => {
      socket = new WebSocket(wsUrl('/queue/stream'))
      socket.onopen = () => {
        attempt = 0
        setStatus('live')
      }
      socket.onmessage = (msg) => {
        const event = JSON.parse(String(msg.data)) as { type?: unknown; item?: unknown }
        if (!isQueueEvent(event)) return
        qc.setQueryData<QueueItem[]>(keys.queue, (old) => applyQueueEvent(old ?? [], event))
      }
      socket.onclose = () => {
        if (closed) return
        setStatus('offline')
        attempt += 1
        retry = setTimeout(connect, Math.min(8000, 500 * 2 ** attempt))
      }
    }
    connect()
    return () => {
      closed = true
      clearTimeout(retry)
      socket?.close()
    }
  }, [enabled, qc])
  return status
}
