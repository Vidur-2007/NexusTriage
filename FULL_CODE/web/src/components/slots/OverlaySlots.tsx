/** Global feature overlays (alert pop-ups, banners, session timer), mounted once in AppLayout: every `slots/overlay/*.tsx`. */
import { collectSlots, type SlotModule } from './collect'
import { SlotList } from './slots'

type NoProps = Record<string, never>

const slots = collectSlots(import.meta.glob<SlotModule<NoProps>>(['./overlay/*.tsx', '!./overlay/*.test.tsx'], { eager: true }))

export function OverlaySlots() {
  if (slots.length === 0) return null
  return (
    <div data-slot-host="overlay" className="no-print">
      <SlotList slots={slots} props={{}} />
    </div>
  )
}
