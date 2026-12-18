/**
 * Feature buttons in the intake form toolbar: every `slots/intake/*.tsx`.
 * `getValues()` is the form as a TriageRequest, or null while it is not valid yet (e.g. no age).
 * `load(values, opts)` is the same load the paper-form scan uses (`opts.check` rings fields amber).
 */
import type { TriageRequest } from '@/api/types'
import type { LoadOptions } from '@/pages/console/IntakeForm'
import type { IntakeInput } from '@/pages/console/schema'
import { collectSlots, type SlotModule } from './collect'
import { SlotList } from './slots'

export interface IntakeSlotProps {
  getValues: () => TriageRequest | null
  load: (values: IntakeInput, options?: LoadOptions) => void
}

const slots = collectSlots(import.meta.glob<SlotModule<IntakeSlotProps>>(['./intake/*.tsx', '!./intake/*.test.tsx'], { eager: true }))

export function IntakeSlots(props: IntakeSlotProps) {
  if (slots.length === 0) return null
  return <SlotList slots={slots} props={props} />
}
