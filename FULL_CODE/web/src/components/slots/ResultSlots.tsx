/** Feature blocks on the console result card: every `slots/result/*.tsx`, props `{ result }`. */
import type { TriageResult } from '@/api/types'
import { collectSlots, type SlotModule } from './collect'
import { SlotList } from './slots'

export interface ResultSlotProps {
  result: TriageResult
}

const slots = collectSlots(import.meta.glob<SlotModule<ResultSlotProps>>(['./result/*.tsx', '!./result/*.test.tsx'], { eager: true }))

export function ResultSlots({ result }: ResultSlotProps) {
  if (slots.length === 0) return null
  return (
    <div data-slot-host="result" className="space-y-3">
      <SlotList slots={slots} props={{ result }} />
    </div>
  )
}
