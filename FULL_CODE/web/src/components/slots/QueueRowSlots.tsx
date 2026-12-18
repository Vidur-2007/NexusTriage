/** Feature badges at the end of each queue row: every `slots/queue-row/*.tsx`, props `{ item }`. */
import type { QueueItem } from '@/api/types'
import { collectSlots, type SlotModule } from './collect'
import { SlotList } from './slots'

export interface QueueRowSlotProps {
  item: QueueItem
}

const slots = collectSlots(import.meta.glob<SlotModule<QueueRowSlotProps>>(['./queue-row/*.tsx', '!./queue-row/*.test.tsx'], { eager: true }))

export function QueueRowSlots({ item }: QueueRowSlotProps) {
  if (slots.length === 0) return null
  return (
    <div data-slot-host="queue-row" className="col-span-full flex flex-wrap items-center gap-1.5 text-xs">
      <SlotList slots={slots} props={{ item }} />
    </div>
  )
}
